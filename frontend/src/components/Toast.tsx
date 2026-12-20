import { useEffect, useState } from "react";
import { CheckCircle2, X } from "lucide-react";
export function ToastHost() {
  const [message, setMessage] = useState("");
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    function notify(event: Event) {
      setMessage((event as CustomEvent<string>).detail);
      clearTimeout(timer);
      timer = setTimeout(() => setMessage(""), 4000);
    }
    window.addEventListener("finsight-toast", notify);
    return () => {
      window.removeEventListener("finsight-toast", notify);
      clearTimeout(timer);
    };
  }, []);
  return message ? (
    <div className="toast" role="status">
      <CheckCircle2 size={18} />
      <span>{message}</span>
      <button
        type="button"
        aria-label="Dismiss notification"
        onClick={() => setMessage("")}
      >
        <X size={16} />
      </button>
    </div>
  ) : null;
}
