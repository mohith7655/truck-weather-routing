import type { Checkpoint } from '../api/client'
import { clockTime, inches, oneDecimal } from '../format'
import { RiskMark } from './RiskMark'
import styles from './CheckpointDetails.module.css'

/** What the map shows for one checkpoint: ETA, weather, and the risk from each cause. */
export function CheckpointDetails({ checkpoint, loadLb }: { checkpoint: Checkpoint; loadLb: number }) {
  const { mile, eta, time_zone, weather, risk, causes } = checkpoint
  return (
    <div className={styles.details}>
      <h3>{clockTime(eta, time_zone)}</h3>
      <p>Mile {oneDecimal(mile)}</p>
      <p className={styles.risk}>
        <RiskMark risk={risk} withLabel />
      </p>
      {weather && causes ? (
        <table>
          <tbody>
            <tr>
              <th scope="row">Wind</th>
              <td>
                {oneDecimal(weather.wind_mph)} mph, gusts {oneDecimal(weather.gust_mph)}
              </td>
              <td>
                <RiskMark risk={causes.wind} withLabel />
              </td>
            </tr>
            <tr>
              <th scope="row">Rain</th>
              <td>{inches(weather.rain_in_hr)} in/hr</td>
              <td>
                <RiskMark risk={causes.rain} withLabel />
              </td>
            </tr>
            <tr>
              <th scope="row">Snow</th>
              <td>{inches(weather.snow_in_hr)} in/hr</td>
              <td>
                <RiskMark risk={causes.snow} withLabel />
              </td>
            </tr>
            <tr>
              <th scope="row">Load</th>
              <td>{oneDecimal(loadLb)} lb in this wind</td>
              <td>
                <RiskMark risk={causes.load} withLabel />
              </td>
            </tr>
          </tbody>
        </table>
      ) : (
        <p>The forecast doesn’t reach this time yet, so there is no risk level.</p>
      )}
    </div>
  )
}
