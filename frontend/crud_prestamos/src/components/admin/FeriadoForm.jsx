import { useState } from 'react'
import { createFeriado } from '../../api/prestamos'
import ui from '../../styles/components.module.css'
import FormModal from '../ui/FormModal'

export default function FeriadoForm({ onClose, onSaved }) {
  const [fecha, setFecha] = useState('')
  const [descripcion, setDescripcion] = useState('')

  const guardar = async () => {
    const { data } = await createFeriado({ fecha, descripcion: descripcion.trim() })
    onSaved(data)
  }

  return (
    <FormModal
      title="Nuevo feriado"
      description="Ese día no se contará como hábil para plazos de préstamo, recojo de reservas ni retrasos."
      size="sm"
      submitLabel="Registrar feriado"
      onSubmit={guardar}
      onClose={onClose}
    >
      <label className={ui.wide}>
        Fecha
        <input type="date" value={fecha} onChange={event => setFecha(event.target.value)} required autoFocus />
      </label>
      <label className={ui.wide}>
        Descripción
        <input
          value={descripcion}
          onChange={event => setDescripcion(event.target.value)}
          maxLength={150}
          placeholder="Ej. Fiestas Patrias"
          required
        />
      </label>
    </FormModal>
  )
}
