import type { Breadcrumb, ErrorEvent } from "@sentry/react";

// Reset and invite links carry live credentials in the path: never send them to Sentry.
const SECRET_PATHS = /\/(reset-password|invite)\/[^?#]+/g;

export const scrubUrl = (url: string) => url.replace(SECRET_PATHS, "/$1/[filtered]");

export function scrubEvent(event: ErrorEvent): ErrorEvent {
  if (event.request?.url) event.request.url = scrubUrl(event.request.url);
  return event;
}

export function scrubBreadcrumb(crumb: Breadcrumb): Breadcrumb {
  for (const key of ["from", "to", "url"]) {
    if (typeof crumb.data?.[key] === "string") crumb.data[key] = scrubUrl(crumb.data[key]);
  }
  return crumb;
}
