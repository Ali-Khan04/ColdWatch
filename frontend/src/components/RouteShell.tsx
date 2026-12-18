"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import {
  Activity,
  ChartNoAxesCombined,
  Clock3,
  LayoutDashboard,
  Workflow,
} from "lucide-react";

export default function RouteShell({
  children,
}: {
  children: ReactNode;
}) {
  const pathname = usePathname();

  const items = [
    {
      href: "/",
      label: "Overview",
      icon: LayoutDashboard,
    },
    {
      href: "/jobs",
      label: "Job history",
      icon: Clock3,
    },
    {
      href: "/research",
      label: "Research models",
      icon: ChartNoAxesCombined,
    },
  ];

  const title =
    pathname === "/"
      ? "Overview"
      : pathname === "/jobs"
        ? "Job history"
        : pathname.startsWith("/jobs/")
          ? "Execution details"
          : "Research models";

  return (
    <div className="route-shell">

      <aside className="sidebar">

        <Link href="/" className="brand">
          <div className="brand-mark">cw</div>

          <div>
            <div className="brand-name">coldwatch</div>
            <div className="brand-caption">IMAGE OPERATIONS</div>
          </div>
        </Link>

        <div className="sidebar-divider" />

        <div className="nav-section-label">WORKSPACE</div>

        <nav className="sidebar-nav">
          {items.map((item) => {
            const Icon = item.icon;

            const active =
              item.href === "/"
                ? pathname === "/"
                : pathname === item.href ||
                  pathname.startsWith(`${item.href}/`);

            return (
              <Link
                href={item.href}
                key={item.href}
                className={`nav-link ${active ? "active" : ""}`}
              >
                <Icon size={19} />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="sidebar-divider sidebar-lower-divider" />

        <div className="nav-section-label">AWS ENVIRONMENT</div>

        <div className="project-item">
          <Activity size={18} />

          <div>
            <strong>Step Functions</strong>
            <span>Image processing workflow</span>
          </div>
        </div>

        <div className="project-item">
          <Workflow size={18} />

          <div>
            <strong>Lambda</strong>
            <span>Four sequential functions</span>
          </div>
        </div>

        <div className="sidebar-footer">
          <span className="footer-indicator" />
          ColdWatch Research Project
        </div>

      </aside>

      <div className="route-shell-main">

        <header className="topbar">
          <div className="breadcrumbs">
            Workspace
            <span>/</span>
            <strong>{title}</strong>
          </div>

          <div className="topbar-right">
            <span className="route-region">AWS · us-east-1</span>
          </div>
        </header>

        {children}

      </div>

    </div>
  );
}
