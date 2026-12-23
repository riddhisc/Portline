export interface TourStep { title: string; text: string; href: string }
export const TOUR: TourStep[] = [
  { title: "Home", text: "What Portline does and how the road leg connects with the ocean and customs side.", href: "/" },
  { title: "Dashboard", text: "Totals, on-time delivery, a monthly chart, regional performance and what needs attention.", href: "/dashboard/" },
  { title: "Shipments", text: "Every import and export in one list. Filter by status, open a shipment for its details and assign a vehicle.", href: "/shipments/" },
  { title: "Fleet", text: "See which trucks are free, on a job or in the workshop. Open one to set its driver or log maintenance.", href: "/fleet/" },
  { title: "Driver mode", text: "The phone view drivers use to record each step and upload proof of delivery.", href: "/driver/" },
  { title: "Impact", text: "On-time rate, fleet use and corridor delays, counted from your own records.", href: "/impact/" },
  { title: "Data centre", text: "Import shipments from a CSV with a review step before anything is saved, or export them.", href: "/data/" },
  { title: "Outbox (admin only)", text: "Follow the messages queued for Maritera and send failed ones again.", href: "/outbox/" },
  { title: "Field Guide", text: "How the two systems fit together, what is real and what is simulated, plus a glossary.", href: "/guide/" },
];
export const TOUR_EVENT = "pl-open-tour";
