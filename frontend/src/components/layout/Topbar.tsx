"use client";

import { usePathname } from "next/navigation";
import { ChevronRight } from "lucide-react";

function getPageTitle(pathname: string): string {
  if (pathname === "/") return "Overview";
  if (pathname === "/jobs") return "Job history";
  if (pathname === "/estimator") return "Performance estimator";
  if (pathname.startsWith("/jobs/")) return "Execution details";
  if (pathname === "/research") return "Research models";

  return "Workspace";
}

export default function Topbar() {
  const pathname = usePathname();
  const title = getPageTitle(pathname);

  return (
    <header className="topbar">
      <div className="breadcrumbs">
        <span>Workspace</span>
        <ChevronRight size={16} />
        <strong>{title}</strong>
      </div>

      <div className="topbar-right">
        <span className="route-region">AWS · us-east-1</span>
      </div>
    </header>
  );
}
