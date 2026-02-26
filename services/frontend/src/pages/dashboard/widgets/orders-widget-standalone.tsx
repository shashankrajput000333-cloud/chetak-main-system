/**
 * Standalone Orders widget — fetches its own data for lazy-loading.
 */
import { useQuery } from "@tanstack/react-query";
import { tradingApi } from "@/lib/api";
import type { Order } from "@/lib/types";
import { OrdersWidget } from "./orders-widget";

export function OrdersWidgetStandalone() {
  const { data: ordersRes } = useQuery({
    queryKey: ["orders"],
    queryFn: () => tradingApi.listOrders(),
  });
  const orders: Order[] = ordersRes?.data ?? [];

  return <OrdersWidget orders={orders} />;
}
