"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import {
  Activity,
  Calculator,
  BarChart3,
  Clock3,
  LayoutDashboard,
  Workflow,
  SlidersHorizontal,
  BadgeCheck,
} from "lucide-react";

const navigation = [
  {
    label: "Overview",
    href: "/",
    icon: LayoutDashboard,
  },
  {
    label: "Job history",
    href: "/jobs",
    icon: Clock3,
  },
  {
    label: "Performance estimator",
    href: "/estimator",
    icon: Calculator,
  },
  {
    label: "Cost optimizer",
    href: "/optimizer",
    icon: SlidersHorizontal,
  },
  {
    label: "Cost validator",
    href: "/validator",
    icon: BadgeCheck,
  },
  {
    label: "Research models",
    href: "/research",
    icon: BarChart3,
  },
];

export default function Sidebar() {
  const pathname = usePathname();

  return (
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
        {navigation.map((item) => {
          const Icon = item.icon;

          const active =
            item.href === "/"
              ? pathname === "/"
              : pathname === item.href || pathname.startsWith(`${item.href}/`);

          return (
            <Link
              key={item.href}
              href={item.href}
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
          <strong>Amazon Web Services</strong>
          <span>us-east-1</span>
        </div>
      </div>

      <div className="project-item">
        <Workflow size={18} />

        <div>
          <strong>Step Functions</strong>
          <span>Image processing workflow</span>
        </div>
      </div>

      <div className="sidebar-footer">
        <span className="footer-indicator" />
        ColdWatch Research Project
      </div>
    </aside>
  );
}
