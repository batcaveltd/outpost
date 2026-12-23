import type { Overview } from "../api";

/** The four counts on the overview (R15). Not recognized devices are counted apart from New. */
export function OverviewTiles({ data }: { data: Overview }) {
  return (
    <div className="tiles">
      <div className="tile">
        <b>
          {data.watchedUp} of {data.watched}
        </b>
        <span>watched devices are up</span>
      </div>
      <div className={`tile${data.watchedDown > 0 ? " alarm" : ""}`}>
        <b>{data.watchedDown}</b>
        <span>{data.watchedDown === 1 ? "watched device is down now" : "watched devices are down now"}</span>
      </div>
      <div className="tile">
        <b>{data.new}</b>
        <span>{data.new === 1 ? "new device to review" : "new devices to review"}</span>
      </div>
      <div className={`tile${data.notRecognizedToday > 0 ? " flag" : ""}`}>
        <b>{data.notRecognizedToday}</b>
        <span>
          {data.notRecognizedToday === 1
            ? "device you did not recognize was on the network today"
            : "devices you did not recognize were on the network today"}
        </span>
      </div>
    </div>
  );
}
