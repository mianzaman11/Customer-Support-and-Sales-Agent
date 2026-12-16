import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate } from "react-router-dom";
import { z } from "zod";
import { errorMessage } from "../../api/client";
import { Field } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import AuthShell from "./AuthShell";
import { passwordSchema } from "./passwordRules";

const schema = z.object({
  full_name: z.string().trim().min(1, "Enter your name").max(200),
  organization_name: z.string().trim().min(2, "Enter your company name").max(200),
  email: z.email("Enter a valid email"),
  password: passwordSchema,
});
type Values = z.infer<typeof schema>;

export default function RegisterPage() {
  const { register: signUp } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<Values>({ resolver: zodResolver(schema) });

  const onSubmit = async (values: Values) => {
    setError(null);
    try {
      await signUp(values);
      navigate("/app", { replace: true });
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  return (
    <AuthShell title="Create your account" subtitle="Free plan. No card needed."
               footer={<span>Already have an account? <Link to="/login">Log in</Link></span>}>
      <form className="stack" onSubmit={handleSubmit(onSubmit)} noValidate>
        {error && <div className="form-error" role="alert">{error}</div>}
        <Field label="Your name" htmlFor="full_name" error={errors.full_name?.message}>
          <input id="full_name" className="input" autoComplete="name" {...register("full_name")} />
        </Field>
        <Field label="Company" htmlFor="organization_name" error={errors.organization_name?.message}>
          <input id="organization_name" className="input" autoComplete="organization" {...register("organization_name")} />
        </Field>
        <Field label="Work email" htmlFor="email" error={errors.email?.message}>
          <input id="email" className="input" type="email" autoComplete="email" {...register("email")} />
        </Field>
        <Field label="Password" htmlFor="password" error={errors.password?.message}
               hint="At least 8 characters, with a letter and a number.">
          <input id="password" className="input" type="password" autoComplete="new-password" {...register("password")} />
        </Field>
        <button className="btn btn-primary" type="submit" disabled={isSubmitting}>
          {isSubmitting ? "Creating account…" : "Create account"}
        </button>
      </form>
    </AuthShell>
  );
}
