import type { ControlPosition, IControl } from "maplibre-gl";

export interface StudyAreaControlOptions {
  label: string;
  onActivate: () => void;
}

const SVG_NS = "http://www.w3.org/2000/svg";

/** 네 모서리 괄호 모양의 "전체 보기" 아이콘. 글자 이름은 버튼의 aria-label이 맡는다. */
function createIcon(): SVGSVGElement {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 20 20");
  svg.setAttribute("width", "20");
  svg.setAttribute("height", "20");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  const path = document.createElementNS(SVG_NS, "path");
  path.setAttribute("d", "M3 7V3h4M13 3h4v4M17 13v4h-4M7 17H3v-4");
  path.setAttribute("fill", "none");
  path.setAttribute("stroke", "currentColor");
  path.setAttribute("stroke-width", "1.8");
  path.setAttribute("stroke-linecap", "square");
  svg.append(path);
  return svg;
}

/** 지도 오른쪽 위의 "경주시 전체 보기" 버튼. maplibre-gl을 불러오지 않는 순수 DOM 컨트롤이다. */
export class StudyAreaControl implements IControl {
  private readonly options: StudyAreaControlOptions;
  private container: HTMLDivElement | null = null;
  private label: string;

  constructor(options: StudyAreaControlOptions) {
    this.options = options;
    this.label = options.label;
  }

  /** 언어를 바꿀 때 버튼의 이름을 고친다. */
  setLabel(label: string): void {
    this.label = label;
    const button = this.container?.querySelector("button");
    if (button) {
      button.title = label;
      button.setAttribute("aria-label", label);
    }
  }

  onAdd(): HTMLElement {
    const container = document.createElement("div");
    container.className = "maplibregl-ctrl maplibregl-ctrl-group";
    container.addEventListener("contextmenu", (event) => event.preventDefault());

    const button = document.createElement("button");
    button.type = "button";
    button.className = "chigis-ctrl-fit";
    button.title = this.label;
    button.setAttribute("aria-label", this.label);
    button.append(createIcon());
    button.addEventListener("click", this.handleClick);

    container.append(button);
    this.container = container;
    return container;
  }

  onRemove(): void {
    this.container?.querySelector("button")?.removeEventListener("click", this.handleClick);
    this.container?.remove();
    this.container = null;
  }

  getDefaultPosition(): ControlPosition {
    return "top-right";
  }

  private readonly handleClick = (): void => {
    this.options.onActivate();
  };
}
