"use client";
import Link from "next/link";
import { FormEvent, useState } from "react";
import { api } from "@/lib/api";
import { Card, Notice } from "./ui";

type Mode = "login" | "signup" | "forgot" | "reset" | "verify";
const TITLES: Record<Mode, string> = { login: "Sign in", signup: "Create your free account", forgot: "Forgot password", reset: "Choose a new password", verify: "Confirm your email" };

export default function AuthForm({ mode }: { mode: Mode }) {
  const [error, setError] = useState("");
  const [done, setDone] = useState("");

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    const values = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    const token = new URLSearchParams(location.search).get("token") || "";
    try {
      if (mode === "login") {
        await api("/auth/login", "POST", values);
        location.assign("/");
      } else if (mode === "signup") {
        const r = await api("/auth/signup", "POST", values);
        if (r.verification_required) setDone("Check your email to confirm your account.");
        else {
          await api("/auth/login", "POST", values);
          location.assign("/");
        }
      } else if (mode === "forgot") {
        await api("/auth/forgot", "POST", values);
        setDone("If an account exists, a reset link has been sent.");
      } else if (mode === "reset") {
        await api("/auth/reset", "POST", { ...values, token });
        setDone("Password changed. You can sign in.");
      } else {
        await api("/auth/verify", "POST", { token });
        setDone("Email confirmed. You can sign in.");
      }
    } catch (err: any) {
      setError(err.message);
    }
  }

  return (
    <div className="narrow">
      <Card title={TITLES[mode]}>
        {done ? (
          <Notice tone="good">{done} <Link href="/login">Sign in</Link></Notice>
        ) : (
          <form onSubmit={submit}>
            {mode === "signup" && <label>Name<input name="name" autoComplete="name" maxLength={80} /></label>}
            {["login", "signup", "forgot"].includes(mode) && <label>Email<input name="email" type="email" required autoComplete="email" /></label>}
            {["login", "signup", "reset"].includes(mode) && (
              <label>Password{mode !== "login" && " (10 characters minimum)"}
                <input name="password" type="password" required minLength={mode === "login" ? 1 : 10} autoComplete={mode === "login" ? "current-password" : "new-password"} />
              </label>
            )}
            {error && <Notice tone="bad">{error}</Notice>}
            <button type="submit">{mode === "verify" ? "Confirm" : TITLES[mode]}</button>
          </form>
        )}
        {mode === "login" && <p><Link href="/forgot">Forgot password?</Link> · <Link href="/signup">Sign up</Link></p>}
      </Card>
    </div>
  );
}
