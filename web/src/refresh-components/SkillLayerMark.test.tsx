import { render } from "@testing-library/react";
import SkillLayerMark from "@/refresh-components/SkillLayerMark";
import { DEFAULT_LOGO_URL, DEFAULT_LOGO_DARK_URL } from "@/lib/brand";

describe("SkillLayerMark", () => {
  it("renders a light and a dark image pointing at the skiLLLayer assets", () => {
    const { container } = render(<SkillLayerMark size={24} />);
    const srcs = Array.from(container.querySelectorAll("img")).map((img) =>
      img.getAttribute("src")
    );
    expect(srcs).toContain(DEFAULT_LOGO_URL);
    expect(srcs).toContain(DEFAULT_LOGO_DARK_URL);
  });

  it("applies the requested size to both images", () => {
    const { container } = render(<SkillLayerMark size={32} />);
    container.querySelectorAll("img").forEach((img) => {
      expect(img.getAttribute("width")).toBe("32");
      expect(img.getAttribute("height")).toBe("32");
    });
  });

  it("honors explicit height/width over size", () => {
    const { container } = render(<SkillLayerMark width={40} height={16} />);
    const img = container.querySelector("img")!;
    expect(img.getAttribute("width")).toBe("40");
    expect(img.getAttribute("height")).toBe("16");
  });
});
