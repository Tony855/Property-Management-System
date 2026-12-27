import type { ReactNode } from "react";
import { Navigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";

export function ProtectedRoute({ kind, children }: { kind: "platform" | "tenant"; children: ReactNode }) {
  const { session } = useAuth();
  if (!session || session.kind !== kind) return <Navigate to="/login" replace />;
  return <>{children}</>;
}
