import { memo } from 'react'
import type { Checkpoint } from '../api/client'
import { clockTime, inches, oneDecimal } from '../format'
import { RiskMark } from './RiskMark'
import styles from './CheckpointTable.module.css'

interface CheckpointTableProps {
  checkpoints: Checkpoint[]
  open: number | null
  onOpen: (index: number) => void
}

/** Every checkpoint of one route. Clicking a time shows that checkpoint on the map. */
export const CheckpointTable = memo(function CheckpointTable(props: CheckpointTableProps) {
  const { checkpoints, open, onOpen } = props
  return (
    <table className={styles.table}>
      <thead>
        <tr>
          <th scope="col">Arrival</th>
          <th scope="col">
            Wind <small>(gusts)</small>
          </th>
          <th scope="col">Rain</th>
          <th scope="col">Snow</th>
          <th scope="col">Risk</th>
        </tr>
        <tr className={styles.units}>
          <td>local time</td>
          <td>mph</td>
          <td>in/hr</td>
          <td>in/hr</td>
          <td></td>
        </tr>
      </thead>
      <tbody>
        {checkpoints.map(({ mile, eta, time_zone, weather, risk }, index) => (
          <tr key={mile} data-open={index === open}>
            <th scope="row">
              <button type="button" onClick={() => onOpen(index)}>
                {clockTime(eta, time_zone)}
              </button>
              <small>mile {oneDecimal(mile)}</small>
            </th>
            {weather ? (
              <>
                <td>
                  {oneDecimal(weather.wind_mph)} <small>({oneDecimal(weather.gust_mph)})</small>
                </td>
                <td>{inches(weather.rain_in_hr)}</td>
                <td>{inches(weather.snow_in_hr)}</td>
              </>
            ) : (
              <td colSpan={3}>No forecast yet</td>
            )}
            <td>
              <RiskMark risk={risk} withLabel />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
})
