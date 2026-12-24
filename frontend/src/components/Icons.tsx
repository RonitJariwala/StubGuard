import type { ComponentType, ReactNode, SVGProps } from "react";

const base: SVGProps<SVGSVGElement> = { width: 18, height: 18, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 2,
  strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true };
export type IconType = ComponentType<SVGProps<SVGSVGElement>>;
const icon =
  (paths: ReactNode): IconType =>
  (props) => (
    <svg {...base} {...props}>
      {paths}
    </svg>
  );

export const IconDoc = icon(<><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5M9 13h6M9 17h4" /></>);
export const IconQueue = icon(<><path d="M8 6h13M8 12h13M8 18h13" /><circle cx="3.5" cy="6" r="1" /><circle cx="3.5" cy="12" r="1" /><circle cx="3.5" cy="18" r="1" /></>);
export const IconBook = icon(<><path d="M4 19.5V5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2.5z" /><path d="M8 7h7M8 11h5" /></>);
export const IconSearch = icon(<><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></>);
export const IconUpload = icon(<><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5M12 17v-6M9.5 13.5 12 11l2.5 2.5" /></>);
export const IconDownload = icon(<><path d="M12 4v11M7.5 10.5 12 15l4.5-4.5M5 20h14" /></>);
export const IconPlus = icon(<><path d="M12 5v14M5 12h14" /></>);
export const IconKeyboard = icon(<><rect x="2" y="6" width="20" height="12" rx="2" /><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10" /></>);
export const IconSliders = icon(<><path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12" /><circle cx="16" cy="6" r="2" /><circle cx="10" cy="12" r="2" /><circle cx="18" cy="18" r="2" /></>);
export const IconMenu = icon(<path d="M4 7h16M4 12h16M4 17h16" />);
export const IconClose = icon(<path d="M6 6l12 12M18 6 6 18" />);
export const IconChevron = icon(<path d="m6 9 6 6 6-6" />);
export const IconLeft = icon(<path d="m15 18-6-6 6-6" />);
export const IconRight = icon(<path d="m9 18 6-6-6-6" />);
export const IconCheck = icon(<path d="M5 12.5 10 17 19 7" />);
