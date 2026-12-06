import type { components } from "../api/schema";

type S = components["schemas"];

export const slaStageLabels: Record<S["StageEnum"], string> = {
  handling: "Preparação",
  transit: "Transporte",
};

export const clockStatusLabels: Record<S["ClockStatusEnum"], string> = {
  on_track: "no prazo",
  at_risk: "em risco",
  breached: "atrasado",
  met: "cumprido",
  missed: "descumprido",
  canceled: "cancelado",
};

export const orderStageLabels: Record<S["CurrentStageEnum"], string> = {
  placed: "Criado",
  paid: "Pago",
  shipped: "Enviado",
  delivered: "Entregue",
  canceled: "Cancelado",
};

export const eventTypeLabels: Record<S["TypeEnum"], string> = {
  "order.created": "Pedido criado",
  "order.paid": "Pagamento aprovado",
  "order.shipped": "Pedido enviado",
  "order.delivered": "Pedido entregue",
  "order.canceled": "Pedido cancelado",
};
