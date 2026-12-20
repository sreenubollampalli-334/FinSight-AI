import {
  ArrowRight,
  BarChart3,
  BookOpen,
  BrainCircuit,
  ChartNoAxesCombined,
  Eye,
  EyeOff,
  FileCheck,
  GitCompare,
  LockKeyhole,
  ShieldCheck,
} from "lucide-react";
import { Link, Navigate, useNavigate, useLocation } from "react-router-dom";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useAuth } from "../hooks/useAuth";
import {
  Button,
  ErrorState,
  LinkButton,
  Loading,
  Notice,
} from "../components/Common";
export function Brand() {
  return (
    <Link to="/" className="brand">
      <span className="brand-mark">
        <ChartNoAxesCombined size={22} strokeWidth={2.5} />
      </span>
      <span>
        FinSight<span className="brand-ai"> AI</span>
      </span>
    </Link>
  );
}
export function LandingPage() {
  const { session } = useAuth();
  return (
    <main className="landing">
      <nav className="landing-nav">
        <Brand />
        <div className="flex gap-3 items-center">
          <Link to="/login" className="muted">
            Log in
          </Link>
          <LinkButton to={session ? "/dashboard" : "/register"}>
            Get started <ArrowRight size={16} />
          </LinkButton>
        </div>
      </nav>
      <section className="landing-hero">
        <div className="hero-copy">
          <div className="hero-indicator">
            <span className="status-dot" /> AI-powered financial research
          </div>
          <h1>
            Financial intelligence,
            <br />
            <span>grounded in evidence.</span>
          </h1>
          <p>
            Explore SEC filings, compare company fundamentals, and transform
            financial questions into structured research with an integrated team
            of AI agents.
          </p>
          <div className="hero-actions">
            <LinkButton to={session ? "/dashboard" : "/register"}>
              Start researching <ArrowRight size={18} />
            </LinkButton>
            <LinkButton to="/login" variant="secondary">
              Sign in
            </LinkButton>
          </div>
          <small>For financial research and educational analysis.</small>
        </div>
        <div className="hero-workflow">
          <header>
            <div className="flex gap-2 items-center">
              <span className="workflow-icon">
                <BrainCircuit size={20} />
              </span>
              <div>
                <b>Multi-agent research</b>
                <p>How a question becomes a report</p>
              </div>
            </div>
            <span className="ticker-chip">Architecture</span>
          </header>
          <div className="workflow-question">
            <small>Research question</small>
            <strong>
              How does Apple's financial performance compare with Microsoft?
            </strong>
          </div>
          <div className="workflow-steps">
            {[
              [BrainCircuit, "Supervisor", "Plan research"],
              [BookOpen, "Research & retrieval", "Find SEC filing evidence"],
              [BarChart3, "Financial analysis", "Calculate reported metrics"],
              [ShieldCheck, "Verification", "Check claims against sources"],
              [FileCheck, "Report generation", "Compile cited findings"],
            ].map(([Icon, title, sub], i) => {
              const I = Icon as typeof BrainCircuit;
              return (
                <div key={i}>
                  <span className="workflow-icon">
                    <I size={19} />
                  </span>
                  <div>
                    <strong>{String(title)}</strong>
                    <small>{String(sub)}</small>
                  </div>
                  <span className="workflow-step-number">{i + 1}</span>
                </div>
              );
            })}
          </div>
        </div>
      </section>
      <section className="landing-features">
        <h2>Research with the source in view.</h2>
        <div className="feature-grid">
          {[
            [
              BookOpen,
              "SEC filings",
              "Explore financial disclosures with citation-backed evidence.",
            ],
            [
              BarChart3,
              "Deterministic metrics",
              "View reported values and backend-calculated financial ratios.",
            ],
            [
              GitCompare,
              "Company comparison",
              "Investigate historical performance across supported companies.",
            ],
            [
              ShieldCheck,
              "Verified findings",
              "Inspect verification summaries, source links and limitations.",
            ],
          ].map(([Icon, title, text], i) => {
            const I = Icon as typeof BrainCircuit;
            return (
              <article key={i}>
                <I size={24} />
                <h3>{String(title)}</h3>
                <p>{String(text)}</p>
              </article>
            );
          })}
        </div>
      </section>
      <footer>
        <Brand />
        <span>Financial research and educational analysis</span>
      </footer>
    </main>
  );
}
const loginSchema = z.object({
  email: z.email("Enter a valid email address"),
  password: z.string().min(1, "Enter your password").max(1024),
});
const registerSchema = z
  .object({
    full_name: z.string().trim().min(1, "Enter your name").max(255),
    email: z.email("Enter a valid email address"),
    password: z.string().min(12, "Use at least 12 characters").max(1024),
    confirm: z.string(),
  })
  .refine((data) => data.password === data.confirm, {
    path: ["confirm"],
    message: "Passwords must match",
  });
type LoginValues = z.infer<typeof loginSchema>;
type RegisterValues = z.infer<typeof registerSchema>;
function AuthFrame({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: React.ReactNode;
}) {
  return (
    <main className="auth-page">
      <div className="auth-side">
        <Brand />
        <div>
          <span className="eyebrow">Financial research workspace</span>
          <h1>
            Find the facts.
            <br />
            Follow the evidence.
          </h1>
          <p>
            Research financial performance with a team of specialized AI agents,
            SEC data, and verified sources.
          </p>
          <div className="auth-benefits">
            <span>
              <LockKeyhole size={17} /> Secure private research
            </span>
            <span>
              <FileCheck size={17} /> Citation-backed reports
            </span>
            <span>
              <GitCompare size={17} /> Company comparison
            </span>
          </div>
        </div>
        <small>FinSight AI · Financial research and education</small>
      </div>
      <div className="auth-main">
        <div className="auth-card">
          <div className="mobile-brand">
            <Brand />
          </div>
          <span className="eyebrow">FinSight workspace</span>
          <h1>{title}</h1>
          <p>{subtitle}</p>
          {children}
        </div>
      </div>
    </main>
  );
}
function PasswordInput({
  id,
  registration,
  show,
  onToggle,
  placeholder,
}: {
  id: string;
  registration: ReturnType<ReturnType<typeof useForm<LoginValues>>["register"]>;
  show: boolean;
  onToggle: () => void;
  placeholder: string;
}) {
  return (
    <div className="password-input">
      <input
        id={id}
        type={show ? "text" : "password"}
        placeholder={placeholder}
        autoComplete={
          id === "login-password" ? "current-password" : "new-password"
        }
        {...registration}
      />
      <button
        type="button"
        aria-label={show ? "Hide password" : "Show password"}
        onClick={onToggle}
      >
        {show ? <EyeOff size={17} /> : <Eye size={17} />}
      </button>
    </div>
  );
}
export function LoginPage() {
  const auth = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [show, setShow] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({ resolver: zodResolver(loginSchema) });
  if (auth.loading) return <Loading label="Restoring your session" />;
  if (auth.session) return <Navigate to="/dashboard" replace />;
  return (
    <AuthFrame
      title="Welcome back"
      subtitle="Sign in to your financial research workspace."
    >
      {(location.state as { registered?: boolean } | null)?.registered && (
        <Notice success>Account created. Sign in to continue.</Notice>
      )}
      <form
        className="auth-form"
        onSubmit={handleSubmit(async (data) => {
          setError(null);
          try {
            await auth.login(data.email, data.password);
            const from = (location.state as { from?: string } | null)?.from;
            navigate(
              from?.startsWith("/") && !from.startsWith("//")
                ? from
                : "/dashboard",
              { replace: true },
            );
          } catch (e) {
            setError(e);
          }
        })}
      >
        <label className="field">
          Email address
          <input
            type="email"
            autoComplete="email"
            placeholder="you@example.com"
            {...register("email")}
          />
          {errors.email && (
            <small className="form-error" role="alert">
              {errors.email.message}
            </small>
          )}
        </label>
        <label className="field">
          Password
          <PasswordInput
            id="login-password"
            registration={register("password")}
            show={show}
            onToggle={() => setShow((x) => !x)}
            placeholder="Enter your password"
          />
          {errors.password && (
            <small className="form-error" role="alert">
              {errors.password.message}
            </small>
          )}
        </label>
        {Boolean(error) && <ErrorState error={error} />}
        <Button disabled={isSubmitting} className="auth-submit">
          {isSubmitting ? "Signing in…" : "Sign in"}
          <ArrowRight size={17} />
        </Button>
      </form>
      <p className="auth-switch">
        New to FinSight? <Link to="/register">Create an account</Link>
      </p>
    </AuthFrame>
  );
}
export function RegisterPage() {
  const auth = useAuth();
  const navigate = useNavigate();
  const [show, setShow] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterValues>({ resolver: zodResolver(registerSchema) });
  if (auth.loading) return <Loading label="Restoring your session" />;
  if (auth.session) return <Navigate to="/dashboard" replace />;
  return (
    <AuthFrame
      title="Create your account"
      subtitle="Start building your personal research library."
    >
      <form
        className="auth-form"
        onSubmit={handleSubmit(async (data) => {
          setError(null);
          try {
            await auth.register({
              full_name: data.full_name,
              email: data.email,
              password: data.password,
            });
            navigate("/login", { state: { registered: true }, replace: true });
          } catch (e) {
            setError(e);
          }
        })}
      >
        <label className="field">
          Full name
          <input
            autoComplete="name"
            placeholder="Your full name"
            {...register("full_name")}
          />
          {errors.full_name && (
            <small className="form-error" role="alert">
              {errors.full_name.message}
            </small>
          )}
        </label>
        <label className="field">
          Email address
          <input
            type="email"
            autoComplete="email"
            placeholder="you@example.com"
            {...register("email")}
          />
          {errors.email && (
            <small className="form-error" role="alert">
              {errors.email.message}
            </small>
          )}
        </label>
        <label className="field">
          Password
          <div className="password-input">
            <input
              type={show ? "text" : "password"}
              autoComplete="new-password"
              placeholder="At least 12 characters"
              {...register("password")}
            />
            <button
              type="button"
              aria-label={show ? "Hide password" : "Show password"}
              onClick={() => setShow((s) => !s)}
            >
              {show ? <EyeOff size={17} /> : <Eye size={17} />}
            </button>
          </div>
          {errors.password && (
            <small className="form-error" role="alert">
              {errors.password.message}
            </small>
          )}
        </label>
        <label className="field">
          Confirm password
          <input
            type={show ? "text" : "password"}
            autoComplete="new-password"
            placeholder="Confirm password"
            {...register("confirm")}
          />
          {errors.confirm && (
            <small className="form-error" role="alert">
              {errors.confirm.message}
            </small>
          )}
        </label>
        {Boolean(error) && <ErrorState error={error} />}
        <Button className="auth-submit" disabled={isSubmitting}>
          {isSubmitting ? "Creating account…" : "Create account"}
          <ArrowRight size={17} />
        </Button>
      </form>
      <p className="auth-switch">
        Already registered? <Link to="/login">Sign in</Link>
      </p>
    </AuthFrame>
  );
}
