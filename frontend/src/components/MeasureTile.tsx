/** One of the five figures on Settings (R60): what it is, its value, and how it was counted. */
export function MeasureTile({ title, value, reason }: { title: string; value: string; reason: string }) {
  return (
    <div className="tile">
      <h3>{title}</h3>
      <b>{value}</b>
      <span>{reason}</span>
    </div>
  );
}
