"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Compass,
  Database,
  FileUser,
  LayoutGrid,
  Mail,
  Send,
  UserCheck,
} from "lucide-react";
import { useProfileContext } from "./ProfileContext";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutGrid },
  { href: "/profile", label: "My Profile", icon: FileUser },
  { href: "/discover", label: "Discover Founders", icon: Compass },
  { href: "/founders", label: "Founder Details", icon: UserCheck },
  { href: "/studio", label: "Email Studio", icon: Mail },
  { href: "/tracker", label: "Outreach Tracker", icon: Send },
  { href: "/data", label: "Data & Sources", icon: Database },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { activeProfileSummary, profiles, setActiveProfileId } = useProfileContext();

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 lg:flex">
      <aside className="border-b border-slate-200 bg-white lg:flex lg:w-60 lg:shrink-0 lg:flex-col lg:border-b-0 lg:border-r">
        <div className="border-b border-slate-200 px-5 py-4">
          <Link href="/" className="text-base font-semibold tracking-tight text-slate-900">
            FounderReach
          </Link>
          <p className="text-xs text-slate-500">Indian startup outreach</p>
        </div>

        <nav className="flex gap-1 overflow-x-auto px-3 py-3 lg:flex-1 lg:flex-col lg:overflow-visible">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/"
                ? pathname === "/"
                : pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex shrink-0 items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                  active
                    ? "bg-slate-900 text-white"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="hidden space-y-3 border-t border-slate-200 p-4 lg:block">
          {profiles.length > 0 ? (
            <div>
              <label className="mb-1 block text-[11px] font-medium text-slate-500">
                Profile
              </label>
              <select
                value={activeProfileSummary?.id ?? ""}
                onChange={(e) => setActiveProfileId(Number(e.target.value))}
                className="w-full rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-800"
              >
                {profiles.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.full_name}
                  </option>
                ))}
              </select>
            </div>
          ) : (
            <Link
              href="/profile"
              className="block rounded-md border border-dashed border-slate-300 px-3 py-2 text-xs font-medium text-slate-600 hover:border-slate-400 hover:text-slate-900"
            >
              Add your profile →
            </Link>
          )}

          <div className="flex items-center gap-2 text-[11px] text-slate-500">
            <span className="h-2 w-2 shrink-0 rounded-full bg-emerald-500" />
            <span>Safe test mode active</span>
          </div>
        </div>
      </aside>

      <main className="min-w-0 flex-1 px-4 py-6 sm:px-6 lg:px-8">
        <div className="mx-auto max-w-5xl">{children}</div>
      </main>
    </div>
  );
}
