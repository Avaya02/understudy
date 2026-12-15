// Set to false to go back to the sky drawn in code.
const USE_PHOTO = false;

export function HeroBackdrop() {
  return USE_PHOTO ? <PhotoSky /> : <DrawnSky />;
}

// A generated photo (web/public/hero.webp). Zoomed toward the top-left so the corner watermark falls outside the panel.
function PhotoSky() {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden bg-[#0b0b0b]">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/hero.webp" alt="" className="absolute inset-0 h-full w-full origin-[35%_35%] scale-[1.12] object-cover" />
      <div
        className="absolute inset-0"
        style={{
          background:
            "radial-gradient(ellipse 55% 45% at 50% 50%, rgb(0 0 0 / 0.4), transparent 75%), linear-gradient(to bottom, rgb(0 0 0 / 0.15), transparent 40%, rgb(0 0 0 / 0.35))",
        }}
      />
    </div>
  );
}

// The sky drawn in code: lit noise clouds with a slight colour split, a light streak and fine lines.
function DrawnSky() {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden bg-[#0b0b0b]">
      <svg
        className="absolute -inset-4 h-[calc(100%+2rem)] w-[calc(100%+2rem)] opacity-95"
        style={{ maskImage: "linear-gradient(to bottom, transparent 12%, black 58%)" }}
      >
        <filter id="clouds" x="0" y="0" width="100%" height="100%">
          <feTurbulence type="fractalNoise" baseFrequency="0.0026 0.0068" numOctaves="7" seed="11" result="noise" />
          <feColorMatrix
            in="noise"
            type="matrix"
            values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  2.6 0 0 0 -1.05"
            result="mass"
          />
          <feDiffuseLighting in="noise" surfaceScale="22" diffuseConstant="1.25" lightingColor="#efe9df" result="light">
            <feDistantLight azimuth="235" elevation="34" />
          </feDiffuseLighting>
          <feComposite in="light" in2="mass" operator="in" result="lit" />
          <feColorMatrix in="lit" type="matrix" values="1 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0" result="red" />
          <feOffset in="red" dx="4" result="redShift" />
          <feColorMatrix in="lit" type="matrix" values="0 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 1 0" result="cyan" />
          <feOffset in="cyan" dx="-3" result="cyanShift" />
          <feBlend in="redShift" in2="cyanShift" mode="screen" />
        </filter>
        <rect width="100%" height="100%" filter="url(#clouds)" />
      </svg>

      <div
        className="absolute top-[6%] right-[-6%] h-[42%] w-[72%] -skew-y-6 opacity-40 mix-blend-screen blur-[26px]"
        style={{
          background:
            "linear-gradient(90deg, transparent 0%, #ff5a3c 26%, #ffcf5a 40%, #7be08a 52%, #74c8ff 64%, #b48cff 78%, transparent 100%)",
          maskImage:
            "repeating-linear-gradient(to bottom, black 0 2px, rgb(0 0 0 / 0.35) 2px 6px), linear-gradient(90deg, transparent, black 30%)",
          maskComposite: "intersect",
        }}
      />

      <div
        className="absolute inset-0 opacity-60 mix-blend-overlay"
        style={{ background: "repeating-linear-gradient(118deg, rgb(255 255 255 / 0.09) 0 1px, transparent 1px 5px)" }}
      />

      <div
        className="absolute inset-0"
        style={{
          background:
            "radial-gradient(ellipse 60% 45% at 50% 52%, rgb(0 0 0 / 0.45), transparent 75%), linear-gradient(160deg, rgb(0 0 0 / 0.7) 0%, transparent 45%)",
        }}
      />
    </div>
  );
}
