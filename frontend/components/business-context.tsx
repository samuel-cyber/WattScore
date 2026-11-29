"use client";
import { createContext, useContext } from "react";
import type { BusinessSummary, ControlChart } from "@/lib/types";

export type BusinessCtx = {
  id: string;
  chart: ControlChart | undefined;
  chartError: Error | undefined;
  demo: BusinessSummary[] | undefined;
  reloadChart: () => void;
  version: number; // bumps after any write so pages refetch ladder/financing
  bump: () => void;
};

export const BusinessContext = createContext<BusinessCtx | null>(null);

export function useBusiness() {
  const ctx = useContext(BusinessContext);
  if (!ctx) throw new Error("useBusiness outside BusinessContext");
  return ctx;
}
