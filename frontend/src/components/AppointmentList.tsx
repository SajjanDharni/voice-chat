import type { Appointment } from '@/types/api'

/** The selected agent's appointments, soonest first. Read-only: the agent books them. */
export const AppointmentList = ({ appointments }: { appointments: Appointment[] }) => (
  <section className="panel appointments">
    <h2>Appointments</h2>
    {appointments.length ? (
      <ul>
        {appointments.map((appointment) => (
          <li key={appointment.id}>
            <strong>
              {appointment.date} {appointment.time.slice(0, 5)}
            </strong>
            <span>{appointment.reason}</span>
          </li>
        ))}
      </ul>
    ) : (
      <p className="muted">None yet. Ask the agent to book one.</p>
    )}
  </section>
)
