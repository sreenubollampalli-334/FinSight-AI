import {
  AlertCircle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  LoaderCircle,
  Inbox,
  X,
} from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { errorMessage } from "../api/client";
import { active, labels, safeSource } from "../utils";

export function Button({
  children,
  variant = "primary",
  className = "",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
}) {
  return (
    <button className={"button " + variant + " " + className} {...props}>
      {children}
    </button>
  );
}
export function LinkButton({
  to,
  children,
  variant = "primary",
}: {
  to: string;
  children: ReactNode;
  variant?: "primary" | "secondary" | "ghost";
}) {
  return (
    <Link className={"button " + variant} to={to}>
      {children}
    </Link>
  );
}
export function PageHeading({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <header className="page-heading">
      <div>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {actions && <div className="heading-actions">{actions}</div>}
    </header>
  );
}
export function Panel({
  children,
  title,
  description,
  action,
  className = "",
}: {
  children: ReactNode;
  title?: string;
  description?: string;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <section className={"panel " + className}>
      {title && (
        <header className="panel-header">
          <div>
            <h2>{title}</h2>
            {description && <p>{description}</p>}
          </div>
          {action}
        </header>
      )}
      {children}
    </section>
  );
}
export function StatusBadge({ status }: { status: string }) {
  return (
    <span className={"status status-" + status}>
      <span className="status-dot" />
      {labels(status)}
    </span>
  );
}
export function Loading({ label = "Loading data…" }: { label?: string }) {
  return (
    <div className="loading" role="status">
      <LoaderCircle size={19} className="spin" />
      {label}
      <div className="skeleton" />
    </div>
  );
}
export function Empty({
  title = "Nothing here yet",
  description,
  action,
}: {
  title?: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <Inbox size={28} />
      <h3>{title}</h3>
      {description && <p>{description}</p>}
      {action}
    </div>
  );
}
export function ErrorState({
  error,
  retry,
}: {
  error: unknown;
  retry?: () => void;
}) {
  return (
    <div className="error-state" role="alert">
      <AlertCircle size={18} />
      <div>{errorMessage(error)}</div>
      {retry && (
        <Button variant="secondary" onClick={retry}>
          Retry
        </Button>
      )}
    </div>
  );
}
export function Notice({
  children,
  success = false,
}: {
  children: ReactNode;
  success?: boolean;
}) {
  return (
    <div
      className={"notice " + (success ? "success" : "")}
      role={success ? "status" : "note"}
    >
      {success ? <CheckCircle2 size={17} /> : <AlertCircle size={17} />}
      <div>{children}</div>
    </div>
  );
}
export function SourceLink({
  url,
  label = "SEC filing",
}: {
  url: string | null | undefined;
  label?: string;
}) {
  const safe = safeSource(url);
  return safe ? (
    <a
      className="source-link"
      href={safe}
      target="_blank"
      rel="noopener noreferrer"
    >
      {label}
      <ExternalLink size={13} />
    </a>
  ) : (
    <span className="muted">Source unavailable</span>
  );
}
export function Pagination({
  offset,
  limit,
  total,
  onChange,
}: {
  offset: number;
  limit: number;
  total: number;
  onChange: (value: number) => void;
}) {
  return (
    <div className="pagination">
      <span>
        {total ? offset + 1 : 0}–{Math.min(offset + limit, total)} of {total}
      </span>
      <div>
        <Button
          variant="secondary"
          aria-label="Previous page"
          disabled={offset === 0}
          onClick={() => onChange(Math.max(0, offset - limit))}
        >
          <ChevronLeft size={16} />
        </Button>
        <Button
          variant="secondary"
          aria-label="Next page"
          disabled={offset + limit >= total}
          onClick={() => onChange(offset + limit)}
        >
          <ChevronRight size={16} />
        </Button>
      </div>
    </div>
  );
}
export function Confirm({
  title,
  description,
  confirm = "Confirm",
  onConfirm,
  onClose,
}: {
  title: string;
  description: string;
  confirm?: string;
  onConfirm: () => void;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog ref={ref} className="dialog" onCancel={onClose}>
      <header>
        <h2>{title}</h2>
        <Button variant="ghost" aria-label="Close dialog" onClick={onClose}>
          <X size={18} />
        </Button>
      </header>
      <p>{description}</p>
      <div className="dialog-actions">
        <Button variant="secondary" onClick={onClose}>
          Cancel
        </Button>
        <Button
          variant="primary"
          onClick={() => {
            onClose();
            onConfirm();
          }}
        >
          {confirm}
        </Button>
      </div>
    </dialog>
  );
}
export function JobStatus({ status }: { status: string }) {
  return (
    <div className="job-status">
      <StatusBadge status={status} />
      {active(status) && <span className="muted">Research is in progress</span>}
    </div>
  );
}
