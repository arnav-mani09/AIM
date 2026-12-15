'use client';

import { FormEvent, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Image from "next/image";
import Link from "next/link";

const baseUrl = process.env.NEXT_PUBLIC_BASE_URL ?? "http://127.0.0.1:8000";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [status, setStatus] = useState<"idle" | "loading" | "error" | "success">("idle");
  const [message, setMessage] = useState("");
  const mounted = useRef(true);
  const submitting = useRef(false);
  const pending = useRef<AbortController | null>(null);
  const redirect = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      pending.current?.abort();
      pending.current = null;
      submitting.current = false;
      if (redirect.current !== null) clearTimeout(redirect.current);
    };
  }, []);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting.current || !mounted.current) return;
    submitting.current = true;
    const controller = new AbortController();
    pending.current = controller;
    let succeeded = false;
    setStatus("loading");
    setMessage("");
    try {
      const params = new URLSearchParams();
      params.append("username", email);
      params.append("password", password);
      const response = await fetch(`${baseUrl}/api/v1/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: params.toString(),
        signal: controller.signal,
      });
      if (!response.ok) {
        const data = await response.json().catch(() => null);
        throw new Error(typeof data?.detail === "string" ? data.detail : "Unable to sign in. Please try again.");
      }
      const data = await response.json();
      if (!mounted.current || pending.current !== controller || controller.signal.aborted) return;
      if (typeof data?.access_token !== "string" || !data.access_token.trim()) {
        throw new Error("Login did not return an access token");
      }
      window.localStorage.setItem("aim_access_token", data.access_token);
      succeeded = true;
      setStatus("success");
      setMessage("Signed in successfully. Redirecting to dashboard...");
      redirect.current = setTimeout(() => {
        if (mounted.current) router.push("/dashboard");
      }, 1200);
    } catch (error) {
      if (mounted.current && pending.current === controller && !controller.signal.aborted) {
        setStatus("error");
        setMessage(error instanceof Error ? error.message : "Unexpected error");
      }
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        submitting.current = succeeded;
      }
    }
  };

  return (
    <main className="mx-auto min-h-screen w-full max-w-md px-6 py-12">
      <Link href="/" className="mb-8 flex items-center gap-2">
        <Image src="/aim-logo.png" alt="AIM logo" width={48} height={48} className="h-12 w-12" />
        <div>
          <p className="text-xs uppercase tracking-[0.5em] text-subtext">AIM</p>
          <p className="text-sm text-subtext">Analyze • Improve • Master</p>
        </div>
      </Link>
      <div className="section-card">
        <h1 className="text-2xl font-semibold text-[#0e1a2e]">Sign in to AIM</h1>
        <p className="mt-2 text-sm text-subtext">Access film uploads, chat, and your team workspaces.</p>
        <form onSubmit={handleSubmit} className="mt-6 flex flex-col gap-4">
          <label className="flex flex-col gap-1 text-sm">
            Email
            <input
              type="email"
              autoComplete="username"
              autoCapitalize="none"
              disabled={status === "loading" || status === "success"}
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              className="rounded-xl border border-stroke bg-transparent px-3 py-2 text-[#0e1a2e] focus:border-accent focus:outline-none"
              required
            />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            Password
            <input
              type="password"
              autoComplete="current-password"
              disabled={status === "loading" || status === "success"}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className="rounded-xl border border-stroke bg-transparent px-3 py-2 text-[#0e1a2e] focus:border-accent focus:outline-none"
              required
            />
          </label>
          <button
            type="submit"
            className="rounded-2xl bg-accent px-4 py-2 font-semibold text-white"
            disabled={status === "loading" || status === "success"}
          >
            {status === "loading" ? "Signing in..." : "Sign in"}
          </button>
          {message && (
            <p role={status === "error" ? "alert" : "status"} className={`text-sm ${status === "error" ? "text-red-500" : "text-green-600"}`}>
              {message}
            </p>
          )}
        </form>
      </div>
    </main>
  );
}
