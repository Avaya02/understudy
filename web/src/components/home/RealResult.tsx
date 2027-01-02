import { Climb } from "./Climb";
import { Heading, WRAP } from "./parts";

/** The one job measured so far, as a climb. On wide screens the words stand in the sky beside the stairs. */
export function RealResult() {
  return (
    <section className="on-ground overflow-x-clip">
      <div className="relative pt-14 lg:pt-20">
        <div className={`${WRAP} pb-12 lg:absolute lg:inset-x-0 lg:z-10`}>
          <Heading lines={["Trained on", "a real job"]} />
          <p className="mt-5 max-w-[20rem] text-[15px] leading-6 text-pretty text-text/85 sm:text-[17px] sm:leading-7 lg:max-w-[18rem] xl:max-w-[21rem]">
            On one job from a real app, a <span className="whitespace-nowrap">ready-made</span> model kept up with the big one. So
            did a small one, once we trained it.
          </p>
        </div>
        <Climb />
      </div>
    </section>
  );
}
