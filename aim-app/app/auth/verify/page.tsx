'use client';

import { Suspense, useEffect, useRef, useState } from "react";
import { useSearchParams, useRouter } from "next/navigation";

const baseUrl = process.env.NEXT_PUBLIC_BASE_URL ?? "http://127.0.0.1:8000";

// useSearchParams needs a Suspense boundary for the page to prerender.
export default function VerifyPage() {
  return (
    <Suspense>
      <Verify />
    </Suspense>
  );
}

function Verify() {
  const params = useSearchParams();
  const router = useRouter();
  const token = params.get("token");
  const requests = useRef(new Map<string, Promise<void>>());
  const [result, setResult] = useState<{ token: string; status: "success" | "error"; message: string } | null>(null);
  const currentResult = result?.token === token ? result : null;
  const status = currentResult?.status ?? (token ? "loading" : "error");
  const message = currentResult?.message ?? (token ? "Verifying your account..." : "Missing verification token.");

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    let redirect: ReturnType<typeof setTimeout> | undefined;
    let request = requests.current.get(token);
    if (!request) {
      request = (async () => {
        const response = await fetch(`${baseUrl}/api/v1/auth/verify`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ token }),
        });
        if (!response.ok) {
          const data = await response.json().catch(() => null);
          throw new Error(typeof data?.detail === "string" ? data.detail : "Verification failed. Please try again.");
        }
      })();
      requests.current.set(token, request);
      const pending = request;
      void request.catch(() => {
        if (requests.current.get(token) === pending) requests.current.delete(token);
      });
    }
    void request.then(() => {
      if (cancelled) return;
      setResult({ token, status: "success", message: "Account verified. Redirecting to sign in..." });
      redirect = setTimeout(() => {
        if (!cancelled) router.push("/auth/login");
      }, 1800);
    }).catch((error) => {
      if (!cancelled) {
        setResult({ token, status: "error", message: error instanceof Error ? error.message : "Verification failed." });
      }
    });
    return () => {
      cancelled = true;
      if (redirect !== undefined) clearTimeout(redirect);
    };
  }, [token, router]);

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-md flex-col justify-center gap-6 px-6 py-12">
      <div className="section-card text-center">
        <h1 className="text-2xl font-semibold text-[#0e1a2e]">Email verification</h1>
        <p role={status === "error" ? "alert" : "status"} className={`mt-4 text-sm ${status === "error" ? "text-red-500" : "text-subtext"}`}>{message}</p>
      </div>
    </main>
  );
}
