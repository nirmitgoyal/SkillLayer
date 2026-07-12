import { cn } from "@opal/utils";
import { DEFAULT_LOGO_URL, DEFAULT_LOGO_DARK_URL } from "@/lib/brand";

// height/width widened to `string | number` to stay assignable to Opal's
// `IconProps` so SkillLayerMark can be passed as an icon-slot reference
// (e.g. `icon={SkillLayerMark}` / `moreIcon2={SkillLayerMark}`).
interface SkillLayerMarkProps {
  size?: number;
  height?: string | number;
  width?: string | number;
  className?: string;
}

export default function SkillLayerMark({
  size = 24,
  height,
  width,
  className,
}: SkillLayerMarkProps) {
  const w = width ?? size;
  const h = height ?? size;
  return (
    <>
      <img
        src={DEFAULT_LOGO_URL}
        alt="skiLLLayer"
        width={w}
        height={h}
        className={cn("dark:hidden", className)}
      />
      <img
        src={DEFAULT_LOGO_DARK_URL}
        alt="skiLLLayer"
        width={w}
        height={h}
        className={cn("hidden dark:block", className)}
      />
    </>
  );
}
