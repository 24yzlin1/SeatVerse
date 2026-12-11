// Entity and error types for the SeatVerse API.
//
// Field names follow the backend contract verbatim:
//   - Envelope and pagination: docs/contracts/api.md §2
//   - Bookings and tickets: api.md §4.1, §4.3
//   - Login and user: docs/contracts/auth.md §14.2
//   - Role and status literals: docs/contracts/enums.md §2.1-§2.6
//
// All time fields are ISO 8601 strings with a timezone offset (samples use
// `+08:00`). The frontend only renders them and never converts timezones.

// ===== Roles and status literals (enums.md) =====

// Role literal; used for interface visibility only. Permissions are enforced
// by the backend.
export type Role = "user" | "organizer";

// Booking status (enums.md §2.4). Derived display states such as "finished"
// or "in progress" are not part of this set.
export type BookingStatus = "reserved" | "cancelled" | "used";

// Ticket status (enums.md §2.5). Derived from the booking status and the
// verification result; shares the literals but not the semantics.
export type TicketStatus = "reserved" | "cancelled" | "used";

// Event status (enums.md §2.2). "In progress" and "ended" are derived from
// time and never written back.
export type EventStatus = "draft" | "published" | "closed" | "cancelled";

// Seat type (enums.md §2.6). The first version only has standard seats.
export type SeatType = "standard";

// ===== Entities (api.md §4.1 / §4.3 / auth.md §14.2) =====

export interface VenueBrief {
  id: number;
  name: string;
}

// Venue inside an event detail; carries one extra field over `VenueBrief`.
export interface VenueDetail {
  id: number;
  name: string;
  capacity: number;
}

// Event object returned by GET /events, GET /events/{id}, POST /events and
// PATCH /events/{id}/status.
//
// Images are site-relative upload URLs; rating aggregates are computed by the
// backend and are null/0 before the first rating. The backend does not return
// an organizer id, so the organizer console filters by the signed-in user.
export interface EventRecord {
  id: number;
  title: string;
  description: string;
  /** ISO 8601 */
  startTime: string;
  /** ISO 8601 */
  endTime: string;
  status: EventStatus;
  venue: VenueDetail;
  organizerName: string;
  /** Cover image URL from POST /api/uploads; "" when unset. */
  coverUrl: string;
  /** Logo image URL from POST /api/uploads; "" when unset. */
  logoUrl: string;
  /** Average score kept to one decimal; null before the first rating. */
  ratingAverage: number | null;
  /** Number of ratings. */
  ratingCount: number;
}

// Request body of POST /events. `venueId` is optional because the backend
// resolves the only configured venue when it is omitted; image URLs come from
// POST /api/uploads.
export interface CreateEventPayload {
  title: string;
  description: string;
  /** ISO 8601 */
  startTime: string;
  /** ISO 8601; must be later than startTime */
  endTime: string;
  venueId?: number;
  coverUrl?: string;
  logoUrl?: string;
}

export interface EventSummary {
  id: number;
  title: string;
  status: EventStatus;
  /** ISO 8601 */
  startTime: string;
  /** ISO 8601; must be later than startTime */
  endTime: string;
  venue: VenueBrief;
}

export interface SeatBrief {
  id: number;
  /** Row number, >= 1 */
  row: number;
  /** Seat number within the row, >= 1 */
  number: number;
  /** Display label, always `{row}排{number}号` */
  label: string;
  seatType: SeatType;
}

// Payload of GET /authentication/me is the user object itself, without an
// extra `{ user }` wrapper (auth.md §14.2 constraint 4).
export interface User {
  id: number;
  name: string;
  email: string;
  role: Role;
  // Site-relative URL returned by POST /api/uploads; "" when unset.
  avatarUrl: string;
}

// Successful login and registration payload (auth.md §14.2).
export interface LoginResponse {
  token: string;
  user: User;
}

// Login request body. The contract only freezes the response (auth.md
// §14.2); the request fields follow the backend implementation
// `{ email, password }`.
export interface LoginPayload {
  email: string;
  password: string;
}

// Request body of PATCH /authentication/me; a site-relative upload URL, or ""
// to clear the avatar.
export interface UpdateAvatarPayload {
  avatarUrl: string;
}

export interface Booking {
  id: number;
  status: BookingStatus;
  /** ISO 8601 */
  createdAt: string;
  /** null unless the booking is cancelled */
  cancelledAt: string | null;
  /** Inline ticket code, 20 characters; rules in docs/contracts/ticket-qr.md */
  ticketCode: string;
  event: EventSummary;
  /** At least one seat, sorted by row then number ascending */
  seats: SeatBrief[];
}

export interface BookingCreateResult {
  items: Booking[];
}

export interface Ticket {
  id: number;
  bookingId: number;
  ticketCode: string;
  status: TicketStatus;
  /** Issue time; equals the createdAt of the booking (same transaction) */
  issuedAt: string;
  /** null until verified */
  verifiedAt: string | null;
  /** User id of the verifier; null until verified */
  verifiedBy: number | null;
  event: EventSummary;
  seats: SeatBrief[];
}

// ===== Organizer roster (docs/contracts/tickets-roster.md) =====

export interface RosterUser {
  id: number;
  name: string;
  email: string;
}

export interface RosterEntry {
  /** Booking id */
  id: number;
  status: BookingStatus;
  createdAt: string;
  cancelledAt: string | null;
  /** Ticket code of the booking; legacy rows may be null */
  ticketCode: string | null;
  user: RosterUser;
  /** Event summary; lets cross-event queries show which event it belongs to */
  event: EventSummary;
  seats: SeatBrief[];
  verifiedAt: string | null;
  verifiedBy: number | null;
}

// ===== Comments (backend: app/scope/comments.py) =====

// Author embedded in a comment; `avatarUrl` is a site-relative URL or "".
export interface CommentUser {
  id: number;
  name: string;
  avatarUrl: string;
}

// One entry of the event discussion list (GET /events/{id}/comments).
export interface Comment {
  id: number;
  /** 1-500 characters; the backend trims it before storing. */
  content: string;
  /** ISO 8601 */
  createdAt: string;
  user: CommentUser;
}

// Request body of POST /events/{id}/comments.
export interface CreateCommentPayload {
  /** 1-500 characters after trimming. */
  content: string;
}

// ===== Ratings (backend: app/scope/ratings.py) =====

// Shared payload of GET and PUT /events/{id}/rating.
export interface EventRatingSummary {
  /** Average score kept to one decimal; null before the first rating. */
  average: number | null;
  /** Number of ratings. */
  count: number;
  /** Score of the signed-in user; null when they have not rated yet. */
  myScore: number | null;
  /** Per-star head count keyed by "1".."5"; a missing key means nobody chose it. */
  distribution: Record<string, number>;
}

// Request body of PUT /events/{id}/rating; the backend only accepts 1-5.
export interface RateEventPayload {
  score: number;
}

// ===== Event lottery (P2 B5, backend: app/scope/lotteries.py) =====

// `open`: configured but not drawn; `drawn`: winners are final (no reset in P2).
export type LotteryStatus = "open" | "drawn";

// One winner of a drawn lottery; `seatLabel` is null once the winning booking
// is cancelled. Public payloads never include email, ticket code or booking id.
export interface LotteryWinner {
  userId: number;
  userName: string;
  seatLabel: string | null;
  /** ISO 8601 */
  drawnAt: string;
}

// Response of GET/PUT /events/{id}/lottery and POST .../lottery/draw.
// `eligibleCount` is only filled for the owning organizer, otherwise null.
export interface EventLottery {
  id: number;
  eventId: number;
  title: string;
  prize: string;
  winnersCount: number;
  status: LotteryStatus;
  /** ISO 8601 */
  createdAt: string;
  drawnAt: string | null;
  eligibleCount: number | null;
  winners: LotteryWinner[];
}

// Request body of PUT /events/{id}/lottery.
export interface SaveLotteryPayload {
  title: string;
  prize: string;
  winnersCount: number;
}

// ===== Pagination (api.md §2) =====

// Pagination structure inside a list envelope; `page` starts at 1.
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  pageSize: number;
}

export interface SeatStatistics {
  eventId: number;
  total: number;
  sold: number;
  locked: number;
  available: number;
  updatedAt: string;
}

// ===== Seat map (aggregate payload of GET /events/{id}/seat-map) =====

export type SeatId = number;
export type EventId = number;

// docs/contracts/enums.md: the first version only has standard seats; the
// `locked` value is reserved and never selectable.
export type EventSeatStatus = "available" | "locked" | "sold";

// Static venue coordinates are adopted verbatim from the backend: meters,
// X points right, Y points up, Z points from the stage towards the rear.
export interface StaticSeat {
  readonly id: SeatId;
  readonly row: number;
  readonly number: number;
  readonly label: string;
  readonly seatType: SeatType;
  readonly x: number;
  readonly y: number;
  readonly z: number;
}

// Event summary rendered by the seat map; `venue` carries the capacity so the
// client can cross-check the seat count.
export interface SeatSelectionEvent {
  id: EventId;
  title: string;
  status: EventStatus;
  /** ISO 8601 */
  startTime: string;
  /** ISO 8601; must be later than startTime */
  endTime: string;
  description: string;
  venue: VenueDetail;
}

// Validated aggregate payload handed to the seatmap components; frozen by the
// request layer so views cannot mutate shared data.
export interface SeatMapData {
  readonly event: SeatSelectionEvent;
  readonly seats: readonly StaticSeat[];
  readonly seatStates: ReadonlyMap<SeatId, EventSeatStatus>;
}

// Local selection only; it is not server state and never means a seat hold.
export type SelectedSeatIds = ReadonlySet<SeatId>;

// ===== Uploads =====

// Result of POST /api/uploads; `url` is site-relative and served from
// /api/uploads, so callers must not prefix a host.
export interface UploadResult {
  url: string;
}

// ===== AI assistant =====

export type AIChatRole = "user" | "assistant";

// One turn of the assistant conversation. The backend caps each content at
// 500 characters and accepts at most 10 messages per request.
export interface AIChatMessage {
  role: AIChatRole;
  content: string;
}

// Payload of POST /ai/chat. `eventId` is optional; when present the backend
// grounds the reply in that event's data.
export interface AIChatRequest {
  eventId?: number;
  messages: AIChatMessage[];
}

// Reply of POST /ai/chat. `suggestions` are follow-up questions offered as
// quick actions; the backend may return an empty list.
export interface AIChatResponse {
  reply: string;
  suggestions: string[];
}

// ===== AI seat recommendation =====

// Preference switches for POST /ai/seat-recommendation. The backend applies
// the documented defaults when a field is omitted; `together` is always true
// in P2 because only contiguous blocks are supported.
export interface SeatPreferences {
  /** Prefer rows closer to the stage. Default: false. */
  nearFront?: boolean;
  /** Prefer the first or last column. Default: false. */
  aisle?: boolean;
  /** P2 only supports contiguous blocks. Default: true. */
  together?: boolean;
  /** Avoid the outermost columns and accessible seats. Default: true. */
  avoidEdges?: boolean;
}

// Request body of POST /ai/seat-recommendation. `count` is 1-6; `note` is
// trimmed and limited to 100 characters by the backend.
export interface AISeatRecommendationRequest {
  eventId: number;
  count: number;
  preferences?: SeatPreferences;
  note?: string;
}

// Which layer produced the ranking/reason. The UI must not display this field.
export type AISeatRecommendationSource = "llm" | "rules";

// Payload of POST /ai/seat-recommendation. `seatIds` and `seats` have exactly
// `count` entries; seats are available and contiguous when the call succeeds.
export interface AISeatRecommendation {
  seatIds: number[];
  seats: SeatBrief[];
  reason: string;
  source: AISeatRecommendationSource;
}

// ===== Errors =====

// Unified exception thrown by the request layer.
//
// Possible `code` values:
//   0   transport failure / timeout
//   -1  response is not a valid envelope (parse failure, missing code/message)
//   any backend business code: 400 / 401 / 403 / 404 / 409 / 429 / 503
export class ApiError extends Error {
  readonly code: number;

  constructor(code: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.code = code;
  }
}
