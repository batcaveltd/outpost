type Props = { size: number };

/** The Outpost logo. The name is always written next to it, so screen readers skip the image. */
export function Logo({ size }: Props) {
  return <img className="logo" src="/icon-192.png" alt="" width={size} height={size} />;
}
