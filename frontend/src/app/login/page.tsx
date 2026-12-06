"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { BarChart3, KeyRound, ShieldCheck } from "lucide-react";
import { z } from "zod";
import { apiRequest } from "@/lib/api";
import { AuthUser, useAuthStore } from "@/lib/auth-store";
import { loginSchema } from "@/lib/schemas";
import {
  Button,
  Card,
  ErrorBanner,
  Input,
  Modal,
  SuccessBanner,
} from "@/components/ui/primitives";

type LoginForm = z.infer<typeof loginSchema>;

const DEMO_ACCOUNTS = [
  { label: "Admin", email: "admin@supplymind.ai", pwd: "Admin1234!" },
  { label: "SC Manager", email: "manager@supplymind.ai", pwd: "Manager1234!" },
  { label: "Inventory", email: "inventory@supplymind.ai", pwd: "Inventory1234!" },
  { label: "Logistics", email: "logistics@supplymind.ai", pwd: "Logistics1234!" },
  { label: "Viewer", email: "viewer@supplymind.ai", pwd: "Viewer1234!" },
];

export default function LoginPage() {
  const router = useRouter();
  const setSession = useAuthStore((s) => s.setSession);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [resetOpen, setResetOpen] = useState(false);
  const [resetEmail, setResetEmail] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [resetStatus, setResetStatus] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
  });

  const onSubmit = async (values: LoginForm) => {
    setErrorMsg(null);
    try {
      const res = await apiRequest<{ access_token: string; user: AuthUser }>(
        "/auth/login",
        {
          method: "POST",
          body: JSON.stringify(values),
        }
      );
      setSession(res.access_token, res.user);
      router.replace("/dashboard");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Login failed");
    }
  };

  const handleRequestReset = async () => {
    setResetStatus(null);
    const res = await apiRequest<{ message: string; dev_reset_token?: string }>(
      "/auth/forgot-password",
      {
        method: "POST",
        body: JSON.stringify({ email: resetEmail }),
      }
    );
    if (res.dev_reset_token) {
      setResetToken(res.dev_reset_token);
      setResetStatus(`Reset token generated (dev mode): ${res.dev_reset_token}`);
    } else {
      setResetStatus(res.message);
    }
  };

  const handleCompleteReset = async () => {
    const res = await apiRequest<{ message: string }>("/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({
        email: resetEmail,
        reset_token: resetToken,
        new_password: newPassword,
      }),
    });
    setResetStatus(res.message);
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] p-4">
      <div className="w-full max-w-md space-y-5">
        <div className="text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-[#6D5AE6] to-[#4F46E5] text-white shadow-md">
            <BarChart3 className="h-6 w-6" />
          </div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight text-slate-900">
            SupplyMind AI
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Predict. Understand. Optimize.
          </p>
        </div>

        <Card>
          <h2 className="text-lg font-semibold text-slate-900">Sign in to platform</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Role-based access to supply-chain intelligence & weather analytics
          </p>

          {errorMsg && (
            <div className="mt-4">
              <ErrorBanner message={errorMsg} />
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="mt-4 space-y-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Work Email
              </label>
              <Input
                type="email"
                placeholder="manager@supplymind.ai"
                {...register("email")}
              />
              {errors.email && (
                <p className="mt-1 text-xs text-[#DC2626]">{errors.email.message}</p>
              )}
            </div>

            <div>
              <div className="mb-1 flex items-center justify-between">
                <label className="text-xs font-medium text-slate-700">Password</label>
                <button
                  type="button"
                  onClick={() => setResetOpen(true)}
                  className="text-xs font-medium text-[#6D5AE6] hover:underline"
                >
                  Forgot password?
                </button>
              </div>
              <Input type="password" placeholder="••••••••" {...register("password")} />
              {errors.password && (
                <p className="mt-1 text-xs text-[#DC2626]">{errors.password.message}</p>
              )}
            </div>

            <Button type="submit" className="w-full" loading={isSubmitting}>
              Sign In
            </Button>
          </form>

          <div className="mt-5 border-t border-slate-100 pt-4">
            <div className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              <ShieldCheck className="h-3.5 w-3.5 text-[#6D5AE6]" />
              Seeded Demonstration Accounts
            </div>
            <div className="flex flex-wrap gap-1.5">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  onClick={() => {
                    setValue("email", acc.email);
                    setValue("password", acc.pwd);
                  }}
                  className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 hover:border-[#6D5AE6] hover:text-[#6D5AE6]"
                >
                  {acc.label}
                </button>
              ))}
            </div>
          </div>

          <p className="mt-4 text-center text-xs text-slate-500">
            Need a new workspace account?{" "}
            <Link href="/register" className="font-semibold text-[#6D5AE6] hover:underline">
              Create account
            </Link>
          </p>
        </Card>
      </div>

      <Modal open={resetOpen} onClose={() => setResetOpen(false)} title="Reset Password">
        <div className="space-y-4">
          <p className="text-xs text-slate-500">
            Enter your account email to generate a time-limited password reset token.
          </p>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Email</label>
            <div className="flex gap-2">
              <Input
                value={resetEmail}
                onChange={(e) => setResetEmail(e.target.value)}
                placeholder="user@supplymind.ai"
              />
              <Button type="button" variant="outline" onClick={handleRequestReset}>
                <KeyRound className="h-4 w-4" /> Request
              </Button>
            </div>
          </div>
          {resetStatus && <SuccessBanner message={resetStatus} />}
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Reset Token</label>
            <Input
              value={resetToken}
              onChange={(e) => setResetToken(e.target.value)}
              placeholder="Paste reset token"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">New Password</label>
            <Input
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Minimum 8 characters"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setResetOpen(false)}>
              Close
            </Button>
            <Button onClick={handleCompleteReset}>Update Password</Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
