type LogoProps = { className?: string };

/** One half arrow. Turned upside down, it is the other one. */
const ARROW = "M15 0V32H10V12L3.6 18.4L0 14.9Z";

/** "swapdown" in Oxanium, saved as a shape so it never waits for the font. Its letters stand on y = 0. */
const NAME =
  "M0 -1V-2.3H7.7Q10.1 -2.3 10.1 -4.7Q10.1 -7 8.2 -7.4L4.2 -8Q0 -8.7 0 -12.6Q0 -17.4 5 -17.4H10.6L11.9 -16.4V-15H5Q2.7 -15 2.7 -12.7Q2.7 -10.6 4.6 -10.3L8.6 -9.6Q12.7 -8.9 12.7 -4.8Q12.7 0 7.7 0H1.3ZM15.2 -16.9 15.5 -17.4H17.7L21.3 -2.3H21.7L26 -17.4H29L33.2 -2.3H33.7L37.3 -17.4H39.5L39.8 -16.9L35.7 0H31.4L27.5 -14.3L23.5 0H19.3ZM46.7 0Q41.7 0 41.7 -5Q41.7 -10.1 46.7 -10.1H52.8V-12.7Q52.8 -15 50.5 -15H43.3V-16.4L44.7 -17.4H50.5Q55.5 -17.4 55.5 -12.3V0ZM44.3 -4.7Q44.3 -2.3 46.7 -2.3H52.8V-7.9H46.7Q44.3 -7.9 44.3 -5.6ZM60.4 6.7V-17.4H69.7Q74.7 -17.4 74.7 -12.3V-5Q74.7 0 69.7 0H63V6.7ZM63 -2.3H69.7Q72.1 -2.3 72.1 -4.7V-12.7Q72.1 -15 69.7 -15H63ZM79.2 -5V-12.3Q79.2 -17.4 84.2 -17.4H90.9V-24.7H93.6V0H84.2Q79.2 0 79.2 -5ZM81.9 -4.7Q81.9 -2.3 84.2 -2.3H90.9V-15H84.2Q81.9 -15 81.9 -12.7ZM98.3 -5V-12.3Q98.3 -17.4 103.3 -17.4H108Q113 -17.4 113 -12.3V-5Q113 0 108 0H103.3Q98.3 0 98.3 -5ZM101 -4.7Q101 -2.3 103.3 -2.3H108Q110.3 -2.3 110.3 -4.7V-12.7Q110.3 -15 108 -15H103.3Q101 -15 101 -12.7ZM115.9 -16.9 116.2 -17.4H118.4L122 -2.3H122.4L126.7 -17.4H129.7L133.9 -2.3H134.4L138 -17.4H140.2L140.5 -16.9L136.4 0H132.1L128.2 -14.3L124.2 0H120ZM143.6 0V-17.4H153Q158 -17.4 158 -12.3V0H155.3V-12.7Q155.3 -15 153 -15H146.3V0Z";

/** The big model goes up and out, and the small one comes down into its place. */
function Swap() {
  return (
    <>
      <path d={ARROW} fill="currentColor" />
      <path d={ARROW} transform="rotate(180 16 16)" className="fill-(--logo-small)" />
    </>
  );
}

/** The two arrows and the name, as one drawing. */
export function Logo({ className = "h-8" }: LogoProps) {
  return (
    <svg viewBox="0 0 192 32" role="img" aria-label="Swapdown" className={className}>
      <g transform="translate(0 1) scale(0.75)">
        <Swap />
      </g>
      <path d={NAME} transform="translate(33 25)" fill="currentColor" />
    </svg>
  );
}

/** Only the two arrows, for where the name does not fit. */
export function LogoIcon({ className = "size-6" }: LogoProps) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <Swap />
    </svg>
  );
}
