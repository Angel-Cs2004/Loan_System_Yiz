import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { activarCuenta } from '../../api/auth'
import { apiError } from '../../api/client'
import styles from './Auth.module.css'
import AuthCard, { ErrorBox, SuccessBox } from './AuthCard'

export default function ActivarCuenta() {
  const [params] = useSearchParams()
  const uid = params.get('uid')
  const token = params.get('token')
  const [error, setError] = useState(uid && token ? '' : 'El enlace de activación está incompleto.')
  const [mensaje, setMensaje] = useState('')
  const enviado = useRef(false)

  useEffect(() => {
    // El ref evita una segunda llamada en desarrollo (React StrictMode monta dos veces).
    if (!uid || !token || enviado.current) return
    enviado.current = true
    activarCuenta(uid, token)
      .then(({ data }) => setMensaje(data?.detail || 'Cuenta activada. Ya puedes iniciar sesión.'))
      .catch(err => setError(apiError(err)))
  }, [uid, token])

  const cargando = !error && !mensaje

  return (
    <AuthCard
      title="Activar cuenta"
      subtitle="Confirmamos tu correo para habilitar tu cuenta."
      footer={<Link to="/login">Ir a iniciar sesión</Link>}
    >
      <ErrorBox message={error} />
      <SuccessBox message={mensaje} />
      {cargando && <p className={styles['auth-note']}>Activando tu cuenta...</p>}
    </AuthCard>
  )
}
