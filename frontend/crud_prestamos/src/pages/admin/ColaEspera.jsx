import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { listColasAdmin, listRecursosColaAdmin } from '../../api/cola'
import { listPrestamos } from '../../api/prestamos'
import { EmptyState, Loading } from '../../components/ui/Feedback'
import Modal from '../../components/ui/Modal'
import Pagination from '../../components/ui/Pagination'
import StatusBadge from '../../components/ui/StatusBadge'
import { useDebounced, usePaginatedList } from '../../hooks/useApiList'
import { formatearFecha, formatearFechaHora } from '../../utils/format'
import { estaSancionado } from '../../utils/sanciones'
import ui from '../../styles/components.module.css'
import styles from './ColaEspera.module.css'

const PAGE_SIZE = 12
const DETAIL_PAGE_SIZE = 5

function estadoRecurso(recurso) {
  if (recurso.estado_ficha !== 'ACTIVA') return ['Dado de baja', 'neutral']
  if (recurso.esperando >= recurso.limite_cola) return ['Cola llena', 'danger']
  if (recurso.esperando) return ['En espera', 'warning']
  return ['Sin espera', 'neutral']
}

function RecursoPreview({ recurso, onOpen }) {
  const [estado, tono] = estadoRecurso(recurso)
  return (
    <button type="button" className={styles.card} onClick={() => onOpen(recurso)}
      aria-label={`Ver cola de reserva de ${recurso.nombre}`}>
      <span className={styles.cardHeader}>
        <span className={styles.titulo}>
          <span className={ui.eyebrow}>{recurso.categoria_nombre || 'SIN CATEGORÍA'}</span>
          <strong>{recurso.nombre}</strong>
        </span>
        <StatusBadge value={estado} tone={tono} />
      </span>
      <span className={styles.disponibilidad}>{recurso.disponibles} de {recurso.total_ejemplares} ejemplares disponibles</span>
      <span className={styles.ocupacion}>
        <strong>{recurso.esperando}/{recurso.limite_cola} en espera</strong>
        <span>{recurso.reservados} reservado(s)</span>
      </span>
      <progress className={tono === 'danger' ? styles.llena : ''} max={recurso.limite_cola}
        value={Math.min(recurso.esperando, recurso.limite_cola)} aria-label="Ocupación de la cola" />
      <span className={styles.ver}>Ver cola de reserva <span aria-hidden="true">→</span></span>
    </button>
  )
}

function Persona({ entrada, pendiente = false }) {
  return (
    <li className={styles.persona}>
      {pendiente && <span className={styles.posicion} aria-label={`Posición ${entrada.posicion}`}>{entrada.posicion}</span>}
      <div className={styles.personaDatos}>
        <Link className={ui.rowLink} to={`/admin/usuarios/${entrada.usuario}`}>{entrada.usuario_nombre || entrada.usuario_email}</Link>
        {pendiente && <span className={styles.secundario}>Sin ejemplar asignado</span>}
        {pendiente && estaSancionado(entrada) && <span className={styles.aviso}>Sancionado hasta {formatearFecha(entrada.suspendido_hasta)}</span>}
        {pendiente && !entrada.usuario_activo && <span className={styles.aviso}>Cuenta no activa</span>}
      </div>
      <span className={styles.fecha}>{formatearFechaHora(entrada.fecha_solicitud)}</span>
    </li>
  )
}

function Reserva({ prestamo }) {
  return (
    <li className={styles.persona}>
      <div className={styles.personaDatos}>
        <Link className={ui.rowLink} to={`/admin/usuarios/${prestamo.usuario}`}>{prestamo.usuario_nombre || prestamo.usuario_email}</Link>
        <Link className={styles.ejemplar} to={`/admin/prestamos/${prestamo.id}`}>Ejemplar: {prestamo.codigo_inventario}</Link>
      </div>
      <StatusBadge value="Reservado" tone="info" />
    </li>
  )
}

function ListaDetalle({ lista, render, vacio }) {
  if (lista.loading) return <Loading />
  if (lista.error) return <div role="alert" className={`${ui.notice} ${ui.error}`}>
    {lista.error} <button type="button" className={ui.link} onClick={lista.reload}>Reintentar</button>
  </div>
  return <>
    {lista.results.length ? <ol className={styles.personas}>{lista.results.map(render)}</ol> : <p className={styles.vacio}>{vacio}</p>}
    <Pagination page={lista.page} count={lista.count} pageSize={DETAIL_PAGE_SIZE} onChange={lista.setPage} />
  </>
}

function Solicitudes({ id, estado }) {
  const fetcher = useCallback(params => listColasAdmin({ ...params, ficha_recurso: id }), [id])
  const lista = usePaginatedList(fetcher, { estado, page_size: DETAIL_PAGE_SIZE })
  const pendiente = estado === 'ESPERANDO'
  return <ListaDetalle lista={lista} render={entrada => <Persona key={entrada.id} entrada={entrada} pendiente={pendiente} />}
    vacio={pendiente ? 'No hay usuarios en espera.' : 'No hay solicitudes de este estado.'} />
}

function ReservasAsignadas({ id }) {
  const fetcher = useCallback(params => listPrestamos({ ...params, ficha_recurso: id, estado: 'RESERVADO' }), [id])
  const lista = usePaginatedList(fetcher, { page_size: DETAIL_PAGE_SIZE })
  return <ListaDetalle lista={lista} render={prestamo => <Reserva key={prestamo.id} prestamo={prestamo} />}
    vacio="No hay reservas pendientes de entrega." />
}

function DetalleCola({ recurso, filtro, onClose, onRefresh }) {
  const [vista, setVista] = useState(filtro === 'ATENDIDO' || filtro === 'CANCELADO' ? filtro : 'ACTUAL')
  const [version, setVersion] = useState(0)
  const actualizar = () => { setVersion(v => v + 1); onRefresh() }
  return (
    <Modal title={recurso.nombre} description={recurso.categoria_nombre || 'Cola de reserva'} size="lg" onClose={onClose}>
      <div className={styles.detalleHeader}>
        <span className={styles.detalleTitulo}>Cola de reserva</span>
        <button type="button" className={ui.link} onClick={actualizar}>Actualizar</button>
      </div>
      <div className={`${ui.segmented} ${styles.tabs}`} role="group" aria-label="Vista de solicitudes">
        {[['ACTUAL', 'Actual'], ['ATENDIDO', 'Atendidas'], ['CANCELADO', 'Canceladas']].map(([value, label]) => (
          <button key={value} type="button" aria-pressed={vista === value} className={vista === value ? ui.segmentActive : ''}
            onClick={() => setVista(value)}>{label}</button>
        ))}
      </div>
      {vista === 'ACTUAL' ? <div className={styles.secciones} key={version}>
        <section className={styles.seccion}>
          <h4>En espera</h4>
          <p className={styles.nota}>Hasta {recurso.limite_cola} personas en espera por recurso.{recurso.esperando > recurso.limite_cola && ' Los turnos anteriores al límite se conservan.'}</p>
          <Solicitudes id={recurso.id} estado="ESPERANDO" />
        </section>
        <section className={styles.seccion}>
          <h4>Reservas asignadas</h4>
          <p className={styles.nota}>Ejemplares reservados y pendientes de entrega, incluida la reserva directa.</p>
          <ReservasAsignadas id={recurso.id} />
        </section>
      </div> : <section className={styles.historial} key={`${vista}-${version}`}>
        <h4>Solicitudes {vista === 'ATENDIDO' ? 'atendidas' : 'canceladas'}</h4>
        {vista === 'ATENDIDO' && <p className={styles.nota}>El historial de la cola no conserva el vínculo con el ejemplar asignado.</p>}
        <Solicitudes id={recurso.id} estado={vista} />
      </section>}
      <footer className={styles.footer}>
        <Link className={ui.link} to={`/admin/recursos/${recurso.id}`}>Ver ficha del recurso</Link>
        <button type="button" className={`${ui.button} ${ui.secondary}`} onClick={onClose}>Cerrar</button>
      </footer>
    </Modal>
  )
}

export default function ColaEspera() {
  const [estado, setEstado] = useState('')
  const [q, setQ] = useState('')
  const [seleccionado, setSeleccionado] = useState(null)
  const cerrar = useCallback(() => setSeleccionado(null), [])
  const busqueda = useDebounced(q.trim())
  const lista = usePaginatedList(listRecursosColaAdmin, { estado, q: busqueda, page_size: PAGE_SIZE })
  return (
    <main className={ui.page}>
      <div className={ui.pageHeading}>
        <div><span className={ui.eyebrow}>SOLICITUDES</span><h2>Cola de reserva</h2><p>Selecciona un recurso para consultar sus turnos y reservas.</p></div>
        <button type="button" className={`${ui.button} ${ui.secondary}`} onClick={lista.reload} disabled={lista.loading}>Actualizar</button>
      </div>
      <section className={`${ui.panel} ${styles.filtros}`}>
        <label className={`${ui.filter} ${styles.buscar}`}>Buscar recurso
          <input type="search" value={q} onChange={e => setQ(e.target.value)} placeholder="Nombre del recurso…" />
        </label>
        <label className={ui.filter}>Mostrar recursos con
          <select value={estado} onChange={e => setEstado(e.target.value)}>
            <option value="">Cualquier solicitud</option>
            <option value="ESPERANDO">Usuarios en espera</option>
            <option value="ATENDIDO">Solicitudes atendidas</option>
            <option value="CANCELADO">Solicitudes canceladas</option>
          </select>
        </label>
        {!lista.loading && !lista.error && <span className={styles.resultado}>{lista.count} recurso(s)</span>}
      </section>
      {lista.loading ? <Loading /> : lista.error ? <p role="alert" className={`${ui.panel} ${ui.error}`}>{lista.error}</p> : !lista.results.length ? (
        <section className={ui.panel}><EmptyState title="No hay recursos con solicitudes" message="Prueba otro nombre o cambia el filtro." /></section>
      ) : <>
        <div className={styles.grid}>{lista.results.map(recurso => <RecursoPreview key={recurso.id} recurso={recurso} onOpen={setSeleccionado} />)}</div>
        <Pagination page={lista.page} count={lista.count} pageSize={PAGE_SIZE} onChange={lista.setPage} />
      </>}
      {seleccionado && <DetalleCola key={seleccionado.id} recurso={lista.results.find(r => r.id === seleccionado.id) || seleccionado} filtro={estado} onClose={cerrar} onRefresh={lista.reload} />}
    </main>
  )
}
