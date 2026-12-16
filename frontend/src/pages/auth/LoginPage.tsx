import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { z } from "zod";
import { errorMessage } from "../../api/client";
import { Field } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import AuthShell from "./AuthShell";

const schema = z.object({
  email: z.email("Enter a valid email"),
  password: z.string().min(1, "Enter your password"),
});
type Values = z.infer<typeof schema>;

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [error, setError] = useState<string | null>(null);
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<Values>({ resolver: zodResolver(schema) });

  const onSubmit = async (values: Values) => {
    setError(null);
    try {
      await login(values.email, values.password);
      const from = (location.state as { from?: string } | null)?.from;
      navigate(from && /^\/(app|accept-invite)/.test(from) ? from : "/app", { replace: true });
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  return (
    <AuthShell title="Log in" footer={<><Link to="/forgot-password">Forgot password?</Link><Link to="/register">Create an account</Link></>}>
      <form className="stack" onSubmit={handleSubmit(onSubmit)} noValidate>
        {error && <div className="form-error" role="alert">{error}</div>}
        <Field label="Email" htmlFor="email" error={errors.email?.message}>
          <input id="email" className="input" type="email" autoComplete="email" {...register("email")} />
        </Field>
        <Field label="Password" htmlFor="password" error={errors.password?.message}>
          <input id="password" className="input" type="password" autoComplete="current-password" {...register("password")} />
        </Field>
        <button className="btn btn-primary" type="submit" disabled={isSubmitting}>
          {isSubmitting ? "Logging in…" : "Log in"}
        </button>
      </form>
    </AuthShell>
  );
}
