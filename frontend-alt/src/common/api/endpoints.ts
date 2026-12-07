// API path constants.
//
// Paths follow the "route path" column of docs/contracts/api.md §3 and do NOT
// include the `/api` prefix: the request client's baseURL owns the prefix,
// and writing `/api` here would produce a doubled prefix.
//
// Path parameters are always passed through `encodeURIComponent` before being
// concatenated. Ticket codes are 20-character Crockford Base32 strings
// (ticket-qr.md §2.1) but are still encoded without assuming a safe charset.

// Encode a single path segment; ids may be numbers so callers can pass
// `booking.id` directly.
const encodePathSegment = (value: string | number): string =>
  encodeURIComponent(String(value));

export const endpoints = {
  authenticationLogin: () => "/authentication/login",
  authenticationRegister: () => "/authentication/register",
  authenticationMe: () => "/authentication/me",
  // PATCH on the same path replaces the signed-in user's avatar.
  authenticationUpdateAvatar: () => "/authentication/me",
  uploads: () => "/uploads",
  aiChat: () => "/ai/chat",
  aiChatStream: () => "/ai/chat/stream",
  aiSeatRecommendation: () => "/ai/seat-recommendation",
  event: (id: string | number) => `/events/${encodePathSegment(id)}`,
  eventSeats: (id: string | number) => `/events/${encodePathSegment(id)}/seats`,
  eventSeatStatistics: (id: string | number) =>
    `/events/${encodePathSegment(id)}/seat-statistics`,
  venueSeats: (id: string | number) => `/venues/${encodePathSegment(id)}/seats`,
  venues: () => "/venues",
  bookingsCreate: () => "/bookings",
  events: () => "/events",
  eventCreate: () => "/events",
  eventDetail: (id: string | number) => `/events/${encodePathSegment(id)}`,
  eventStatus: (id: string | number) =>
    `/events/${encodePathSegment(id)}/status`,
  eventBookings: (id: string | number) =>
    `/events/${encodePathSegment(id)}/bookings`,
  eventRosterSummary: (id: string | number) =>
    `/events/${encodePathSegment(id)}/roster-summary`,
  eventSeatMap: (id: string | number) =>
    `/events/${encodePathSegment(id)}/seat-map`,
  // One path serves both the discussion list and publishing a new comment.
  eventComments: (id: string | number) =>
    `/events/${encodePathSegment(id)}/comments`,
  commentDelete: (id: string | number) =>
    `/events/comments/${encodePathSegment(id)}`,
  // One path serves both the rating summary and submitting a score.
  eventRating: (id: string | number) =>
    `/events/${encodePathSegment(id)}/rating`,
  // Organizer lottery: GET/PUT share one path; drawing is a POST sub-path.
  eventLottery: (id: string | number) =>
    `/events/${encodePathSegment(id)}/lottery`,
  eventLotteryDraw: (id: string | number) =>
    `/events/${encodePathSegment(id)}/lottery/draw`,
  bookingsMe: () => "/bookings/me",
  bookingsSearch: () => "/bookings/search",
  bookingCancel: (id: string | number) =>
    `/bookings/${encodePathSegment(id)}/cancel`,
  bookingTicket: (id: string | number) =>
    `/bookings/${encodePathSegment(id)}/ticket`,
  ticketByCode: (code: string) => `/tickets/${encodePathSegment(code)}`,
  ticketVerify: () => "/tickets/verify",
  ticketVerifyHistory: () => "/tickets/verify/history",
} as const;
