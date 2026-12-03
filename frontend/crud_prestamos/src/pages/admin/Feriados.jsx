import { useState } from 'react'
import { deleteFeriado, listFeriados } from '../../api/prestamos'
import FeriadoForm from '../../components/admin/FeriadoForm'
import ConfirmDialog from '../../components/ui/ConfirmDialog'
import { EmptyState, Loading } from '../../components/ui/Feedback'
import Pagination from '../../components/ui/Pagination'
import { useToast } from '../../components/ui/Toast'
import { usePaginatedList } from '../../hooks/useApiList'
import ui from '../../styles/components.module.css'
import { formatearFecha } from '../../utils/format'
import { fechaLocalPeru } from '../../utils/sanciones'

export default function Feriados() {
  const toast = useToast()
  const lista = usePaginatedList(listFeriados)
  const [crear, setCrear] = useState(false)
  const [borrar, setBorrar] = useState(null)
  const hoy = fechaLocalPeru()

  return (
    <main className={ui.page}>
      <div className={ui.pageHeading}>
        <div>
          <span className={ui.eyebrow}>CONFIGURACIÓN</span>
          <h2>Feriados</h2>
          <p>Días sin atención además de sábados y domingos. No cuentan como hábiles en ningún plazo.</p>
        </div>
        <button className={ui.button} onClick={() => setCrear(true)}>+ Nuevo feriado</button>
      </div>

      <section className={`${ui.panel} ${ui.tablePanel}`}>
        <div className={ui.panelHeading}>
          <div>
            <h3>Listado</h3>
            <p>{lista.count} feriados registrados.</p>
          </div>
        </div>
        {lista.loading && !lista.results.length ? (
          <Loading />
        ) : lista.error ? (
          <p className={`${ui.empty} ${ui.error}`}>{lista.error}</p>
        ) : !lista.results.length ? (
          <EmptyState title="No hay feriados" message="Registra los feriados del año para que los plazos se calculen bien." />
        ) : (
          <div className={ui.tableWrap}>
            <table>
              <thead><tr><th>Fecha</th><th>Descripción</th><th /></tr></thead>
              <tbody>
                {lista.results.map(feriado => {
                  const pasado = feriado.fecha < hoy
                  return (
                    <tr key={feriado.id} style={pasado ? { opacity: 0.55 } : undefined}>
                      <td><strong>{formatearFecha(feriado.fecha)}</strong>{pasado && ' (pasado)'}</td>
                      <td>{feriado.descripcion}</td>
                      <td>
                        <div className={ui.rowActions}>
                          <button className={`${ui.link} ${ui.danger}`} onClick={() => setBorrar(feriado)}>Eliminar</button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
        <Pagination page={lista.page} count={lista.count} onChange={lista.setPage} />
      </section>

      {crear && (
        <FeriadoForm
          onClose={() => setCrear(false)}
          onSaved={() => {
            toast.success('Feriado registrado.')
            lista.reload()
          }}
        />
      )}
      {borrar && (
        <ConfirmDialog
          title="Eliminar feriado"
          message={`Se eliminará “${borrar.descripcion}” (${formatearFecha(borrar.fecha)}). Ese día volverá a contar como hábil.`}
          confirmLabel="Eliminar"
          danger
          onConfirm={async () => {
            await deleteFeriado(borrar.id)
            toast.success('Feriado eliminado.')
            lista.reload()
          }}
          onClose={() => setBorrar(null)}
        />
      )}
    </main>
  )
}
