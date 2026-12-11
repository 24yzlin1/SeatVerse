// Unified export surface for the API layer.
//
// Pages and components import only from `@/common/api` and never reference
// internal modules through relative paths, so the implementation can be
// replaced later without touching call sites.
export {
  AUTHORIZATION_HEADER,
  AUTHORIZATION_SCHEME,
  request,
  upload,
} from "./restClient";
export type { HttpMethod, RequestOptions, UploadOptions } from "./restClient";
export {
  RESPONSE_CODE_BAD_REQUEST,
  RESPONSE_CODE_CONFLICT,
  RESPONSE_CODE_FORBIDDEN,
  RESPONSE_CODE_NOT_FOUND,
  RESPONSE_CODE_SERVICE_UNAVAILABLE,
  RESPONSE_CODE_SUCCESS,
  RESPONSE_CODE_TOO_MANY_REQUESTS,
  RESPONSE_CODE_UNAUTHORIZED,
} from "./errorCodes";
export { endpoints } from "./endpoints";
export { streamAiChat } from "./aiChat";
export {
  AVATAR_UPDATE_FAILED_MESSAGE,
  CHAT_REQUEST_FAILED_MESSAGE,
  FALLBACK_MESSAGE,
  IMAGE_UPLOAD_FAILED_MESSAGE,
  MALFORMED_RESPONSE_MESSAGE,
  NETWORK_ERROR_MESSAGE,
  USERNAME_UPDATE_FAILED_MESSAGE,
  RESPONSE_CODE_MESSAGES,
  SEAT_RECOMMENDATION_FAILED_MESSAGE,
  resolveMessage,
} from "./messages";
export { ApiError } from "./types";
export type { ResponseEnvelope } from "./responseEnvelope";
export {
  loadSeatMap,
  loadSeatStatistics,
  requestSeatRecommendation,
  submitBooking,
} from "./seatMap";
export { loadBookingPage, loadBookingWindow } from "./bookings";
export type { BookingQuery } from "./bookings";
export { SeatMapSession, seatMapBlockReason } from "./seatMapSession";
export type { SeatMapApi, SeatMapState } from "./seatMapSession";
export type {
  AIChatMessage,
  AIChatRequest,
  AIChatResponse,
  AIChatRole,
  AISeatRecommendation,
  AISeatRecommendationRequest,
  AISeatRecommendationSource,
  Booking,
  BookingStatus,
  Comment,
  CommentUser,
  CreateCommentPayload,
  CreateEventPayload,
  EventId,
  EventLottery,
  EventRatingSummary,
  EventRecord,
  EventSeatStatus,
  EventStatus,
  EventSummary,
  LoginPayload,
  LoginResponse,
  LotteryStatus,
  LotteryWinner,
  Page,
  RateEventPayload,
  Role,
  RosterEntry,
  RosterUser,
  SaveLotteryPayload,
  SeatBrief,
  SeatId,
  SeatMapData,
  SeatPreferences,
  SeatSelectionEvent,
  SeatType,
  SeatStatistics,
  SelectedSeatIds,
  StaticSeat,
  Ticket,
  TicketStatus,
  UpdateAvatarPayload,
  UploadResult,
  User,
  VenueBrief,
  VenueDetail,
} from "./types";
