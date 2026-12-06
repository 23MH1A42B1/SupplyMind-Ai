"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { BarChart3 } from "lucide-react";
import { z } from "zod";
import { apiRequest } from "@/lib/api";
import { AuthUser, useAuthStore } from "@/lib/auth-store";
import { registerSchema } from "@/lib/schemas";
import { Button, Card, ErrorBanner, Input, Select } from "@/components/ui/primitives";

type RegisterForm = z.infer<typeof registerSchema>;

export default function RegisterPage() {
  const router = useRouter();
  const setSession = useAuthStore((s) => s.setSession);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: { role_name: "Supply Chain Manager" },
  });

  const onSubmit = async (values: RegisterForm) => {
    setErrorMsg(null);
    try {
      const res = await apiRequest<{ access_token: string; user: AuthUser }>(
        "/auth/register",
        {
          method: "POST",
          body: JSON.stringify(values),
        }
      );
      setSession(res.access_token, res.user);
      router.replace("/dashboard");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Registration failed");
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] p-4">
      <div className="w-full max-w-md space-y-5">
        <div className="text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-[#6D5AE6] to-[#4F46E5] text-white shadow-md">
            <BarChart3 className="h-6 w-6" />
          </div>
          <h1 className="mt-3 text-2xl font-bold text-slate-900">Create Account</h1>
          <p className="mt-1 text-sm text-slate-500">SupplyMind AI Intelligence Platform</p>
        </div>

        <Card>
          {errorMsg && (
            <div className="mb-4">
              <ErrorBanner message={errorMsg} />
            </div>
          )}
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Full Name</label>
              <Input placeholder="Alex Rivera" {...register("full_name")} />
              {errors.full_name && (
                <p className="mt-1 text-xs text-[#DC2626]">{errors.full_name.message}</p>
              )}
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Email</label>
              <Input type="email" placeholder="alex@company.com" {...register("email")} />
              {errors.email && (
                <p className="mt-1 text-xs text-[#DC2626]">{errors.email.message}</p>
              )}
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Password</label>
              <Input type="password" placeholder="Minimum 8 characters" {...register("password")} />
              {errors.password && (
                <p className="mt-1 text-xs text-[#DC2626]">{errors.password.message}</p>
              )}
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Role</label>
              <Select {...register("role_name")}>
                <option value="Supply Chain Manager">Supply Chain Manager</option>
                <option value="Inventory Manager">Inventory Manager</option>
                <option value="Logistics Manager">Logistics Manager</option>
                <option value="Viewer">Viewer (Read-only)</option>
              </Select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Department (optional)</label>
              <Input placeholder="Global Logistics" {...register("department")} />
            </div>
            <Button type="submit" className="w-full" loading={isSubmitting}>
              Register & Continue
            </Button>
          </form>
          <p className="mt-4 text-center text-xs text-slate-500">
            Already registered?{" "}
            <Link href="/login" className="font-semibold text-[#6D5AE6] hover:underline">
              Sign in
            </Link>
          </p>
        </Card>
      </div>
    </div>
  );
}
