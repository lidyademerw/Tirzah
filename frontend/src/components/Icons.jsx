const stroke = {
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.6,
  strokeLinecap: "round",
  strokeLinejoin: "round",
};

function Icon({ size = 20, className = "", children }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" className={className} {...stroke}>
      {children}
    </svg>
  );
}

export { TirzahEmblem as RippleMark } from "./Tibeb";

export function Phone({ size = 20, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.13.96.36 1.9.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.91.34 1.85.57 2.81.7A2 2 0 0 1 22 16.92Z" />
    </Icon>
  );
}

export function ShieldIcon({ size = 20, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <path d="M12 3 4 6.5v5.5c0 5 3.4 9.3 8 10.5 4.6-1.2 8-5.5 8-10.5V6.5L12 3Z" />
    </Icon>
  );
}

export function People({ size = 20, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <circle cx="9" cy="8.5" r="2.5" />
      <circle cx="16.5" cy="9.5" r="2" />
      <path d="M4 19c.7-2.8 2.6-4 5-4s4.3 1.2 5 4" />
      <path d="M14.5 15.2c1.8-.2 3.6.8 4.5 3.3" />
    </Icon>
  );
}

export function HeartIcon({ size = 20, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <path d="M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.5-7 10-7 10Z" />
    </Icon>
  );
}

export function Scales({ size = 20, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <path d="M12 4v16" />
      <path d="M6 20h12" />
      <path d="M6 8h12" />
      <path d="M6 8 4 13h4L6 8Z" />
      <path d="M18 8 16 13h4l-2-5Z" />
    </Icon>
  );
}

export function Pin({ size = 20, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <path d="M12 21s6-5.2 6-10a6 6 0 1 0-12 0c0 4.8 6 10 6 10Z" />
      <circle cx="12" cy="11" r="1.8" />
    </Icon>
  );
}

export function FileTextIcon({ size = 20, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z" />
      <path d="M14 3v5h5" />
      <path d="M9 13h6M9 17h4" />
    </Icon>
  );
}

export function LockIcon({ size = 20, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <rect x="5" y="11" width="14" height="9" rx="2" />
      <path d="M8 11V7.5a4 4 0 0 1 8 0V11" />
    </Icon>
  );
}

export function CheckIcon({ size = 16, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <path d="m5 12 4.5 4.5L19 7" />
    </Icon>
  );
}

export function ArrowLeftIcon({ size = 18, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <path d="M19 12H5" />
      <path d="m11 18-6-6 6-6" />
    </Icon>
  );
}

export function ArrowRightIcon({ size = 18, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <path d="M5 12h14" />
      <path d="m13 6 6 6-6 6" />
    </Icon>
  );
}

export function CopyIcon({ size = 18, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <rect x="9" y="9" width="10" height="10" rx="2" />
      <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
    </Icon>
  );
}

export function Leaf({ size = 20, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <path d="M5 19C8 8 16 5 20 4c-1 8-6 14-15 15Z" />
      <path d="M9 14c2-1 4-3 6-6" />
    </Icon>
  );
}

export function PathIcon({ size = 20, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <path d="M5 18c3-6 4-8 7-8s3 3 7-4" />
      <circle cx="5" cy="18" r="1.2" />
    </Icon>
  );
}

export function Hands({ size = 20, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <path d="M8 13V7.5a1.5 1.5 0 0 1 3 0V12" />
      <path d="M11 11.5V6.5a1.5 1.5 0 0 1 3 0V12" />
      <path d="M14 12V8.5a1.5 1.5 0 0 1 3 0V14c0 3-2 5.5-5.5 5.5C8 19.5 6 17 6 14v-2.5a1.5 1.5 0 0 1 3 0" />
    </Icon>
  );
}

export function SwatchIcon({ size = 18, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <circle cx="12" cy="12" r="7.5" />
      <circle cx="12" cy="12" r="2.2" />
      <path d="M12 4.5v2.2M12 17.3v2.2M4.5 12h2.2M17.3 12h2.2" />
    </Icon>
  );
}

export function InfoIcon({ size = 18, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <circle cx="12" cy="12" r="7.5" />
      <path d="M12 11v5" />
      <path d="M12 8h.01" />
    </Icon>
  );
}

export function MenuIcon({ size = 20, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <path d="M4 7h16" />
      <path d="M4 12h16" />
      <path d="M4 17h16" />
    </Icon>
  );
}

export function MessageCircle({ size = 20, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5 8 8 0 0 1-3.4-.8L4 20l1.6-4.1a7.3 7.3 0 0 1-1.1-3.9 7.5 7.5 0 0 1 7.5-7.5h.5a7.5 7.5 0 0 1 7.5 7Z" />
    </Icon>
  );
}

export function CloseIcon({ size = 20, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <path d="m6 6 12 12" />
      <path d="m18 6-12 12" />
    </Icon>
  );
}

export function TelegramIcon({ size = 20, className = "" }) {
  return (
    <Icon size={size} className={className}>
      <path d="M21.5 4.5 2.8 11.7c-.8.3-.8 1.4.1 1.7l4.6 1.5 1.8 5.4c.2.7 1.1.9 1.6.4l2.7-2.7 4.7 3.5c.6.5 1.5.1 1.7-.7L22.9 5.7c.2-.8-.6-1.5-1.4-1.2Z" />
      <path d="M8.5 14.5 19 7" />
    </Icon>
  );
}
