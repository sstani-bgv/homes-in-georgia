// Types mirror docs/ARCHITECTURE.md §4 / §7. Optional fields are tolerant to backend variations.

export type Role = 'superadmin' | 'admin' | 'operator' | 'agent' | 'recruit' | 'daily_rent_manager' | 'car_operator';
/** Hierarchical RBAC (backend models/people.py LEVELS): every role inherits all rights of the lower ones. */
export const ROLE_LEVEL: Record<Role, number> = { recruit: 1, agent: 2, operator: 3, admin: 4, superadmin: 5, daily_rent_manager: 0, car_operator: 0 };
export const atLeast = (u: { role: Role } | null | undefined, role: Role) => !!u && (ROLE_LEVEL[u.role] ?? 0) >= ROLE_LEVEL[role];
/** «Права» (Управление, backend services/perms.py): the user's actions per section, from /auth/me «perms»:
 * r read, c create, u update, d delete. The section-by-section successor of atLeast. */
export type PermSection = 'contracts' | 'originals';
export type PermAction = 'r' | 'c' | 'u' | 'd';
export const can = (u: { perms?: Partial<Record<PermSection, string>> } | null | undefined, s: PermSection, a: PermAction = 'r') => !!u?.perms?.[s]?.includes(a);
/** GET /admin/permissions: the sections and every standard role's rights (the card's checkboxes) */
export interface PermInfo {
  sections: { key: PermSection; label: string; actions: string }[];
  roles: Role[];
  defaults: Record<string, Record<string, string>>;
}
/** GET /users/{id}/perms-history: role = his role then */
export interface PermChange { at: string; by: string | null; role: string | null; changes: Record<string, { from: string; to: string }> }
export const SUPER_ROLES: Role[] = ['superadmin'];
export const ADMIN_ROLES: Role[] = [...SUPER_ROLES, 'admin'];
export const STAFF_ROLES: Role[] = [...ADMIN_ROLES, 'operator'];
/** «Посуточная аренда» (Daily Rent / ApartFlow, Irakli 11-13). daily_rent_manager sees nothing else in the CRM. */
export const DAILY_RENT_ONLY: Role = 'daily_rent_manager';
export const DAILY_RENT_ROLES: Role[] = [...ADMIN_ROLES, DAILY_RENT_ONLY];
/** «Оператор авто» (Stanislav 11-16): sees only «Авто» (backend api/deps.py). */
export const CARS_ONLY: Role = 'car_operator';
export const CARS_ROLES: Role[] = [...ADMIN_ROLES, CARS_ONLY];  // «Авто»: superadmin, admin, car operator only (11-16)
/** users.list role filter for agent pickers: agents, recruits and staff with «Работает как агент» (works_as_agent). */
export const FIELD_FILTER = 'field';

export interface Page<T> { items: T[]; total: number }

export interface UserRef { id: number; name: string; username?: string | null; photo_url?: string | null; agent_tag?: string | null }

export interface Plans { photo: number; showing: number; stickers: number; rental: number; /** «Поднять пост» a day (backend REPOST_LIMIT 3) */ reposts?: number }

export interface User {
  id: number;
  /** /auth/me: a signed contract whose 24 h for the deal ran out — the CRM opens only that deal (features/contracts/DealLock) */
  deal_overdue?: { id: number; address: string | null; client_name: string | null; lead_id: number | null; due_at: string } | null;
  tg_id?: number | null;
  username?: string | null;
  name: string;
  phone?: string | null;
  role: Role;
  level?: number | null;
  mentor_id?: number | null;
  districts: string[];
  is_active: boolean;
  /** name = first_name only, shown across the CRM (migration 0015); full name on the agent's card */
  first_name?: string | null;
  last_name?: string | null;
  login?: string | null;
  photo_url?: string | null;
  /** full date: admins and the user himself only (else null) */
  birth_date?: string | null;
  /** «MM-DD», for everyone who sees the user */
  birthday?: string | null;
  /** admins and the user himself only */
  email?: string | null;
  /** profile fields still empty: name (first + last) / birth_date / phone / email; ie_number for field users */
  profile_missing?: ('name' | 'birth_date' | 'phone' | 'email' | 'ie_number')[];
  /** ИП (ი/მ) registration number: admins and the user himself only */
  ie_number?: string | null;
  exclusive_deals: number;
  plans?: Plans;
  /** the agent's post hashtag without '#' (Zaza, ArturB), unique */
  agent_tag?: string | null;
  /** staff «+ как агент»: also works as an agent (pickers, leads, own objects, leaderboard) */
  works_as_agent?: boolean;
  /** works as an agent: agent / recruit, or staff with works_as_agent */
  field?: boolean;
  /** «Права» per section (can()): his role's, with his own changes */
  perms?: Partial<Record<PermSection, string>>;
  /** «Права» changed for this person (not his role's standard ones) */
  perms_own?: boolean;
  next_level_at?: number | null;
  created_at?: string;
  last_login_at?: string | null;
}

export interface AuthOut { access_token: string; token_type?: string; user: User }

export interface AiFlags {
  owner?: boolean;
  agent_suspect?: boolean;
  /** the site itself marks the ad as an agency's / developer's (listings.seller_type) */
  agency?: boolean;
  duplicate?: boolean;
  reasons?: string[];
}

export interface Listing {
  id: string;
  source?: string | null;
  url?: string | null;
  title?: string | null;
  text?: string | null;
  price?: number | null;
  currency?: string | null;
  district?: string | null;
  address?: string | null;
  bedrooms?: number | null;
  rooms?: number | null;
  area?: number | null;
  photos?: string[];
  ai_flags?: AiFlags | null;
  seller_type?: 'owner' | 'agency';
  created_at?: string | null;
  taken_by?: UserRef | null;
  property_id?: number | null;
  status?: string | null;
  /** objects of our base at this address (archived included): for a side-by-side check, not a dup verdict */
  similar?: SimilarFlat[];
  lat?: number | null;
  lng?: number | null;
  /** the previous agent reached the owner, who won't work with the agency */
  /** the latest «don't call again» note of the flat's archived object (owner refused / rented it out himself) */
  refused?: { by?: string | null; at: string; comment?: string | null; reason?: 'owner_refused' | 'rented_by_owner'; property_id?: number } | null;
  /** the matcher linked this ad to an object already in the base */
  known_object?: { id: number; address?: string | null } | null;
  /** sources marked «Конкурент» that posted the same flat (ingest dedupe) */
  at_competitor?: string[];
  /** «похож»: objects an operator should compare with (pending) */
  matches?: ListingMatch[];
  /** active clients whose questionnaire fits this ad (stage 10) */
  demand?: number;
}

export interface ListingMatch { property_id: number; address?: string | null; score: number; reasons: string[] }
/** a live outside ad of an exclusive object (url hidden unless you may see the owner contacts) */
export interface ExternalAd { listing_id: string; source?: string | null; url?: string | null }
/** «Где ещё выложен» (backend properties.copies): a linked outside ad (level linked; an exclusive's block its publication)
 * or one the duplicate search calls confirmed / probable. */
export interface CopyAd {
  listing_id: string; where: string; url?: string | null; pct?: number | null; level: 'linked' | 'confirmed' | 'probable';
  who?: 'собственник' | 'агент' | null; blocking: boolean; asked?: { at: string; by?: string | null } | null;
}
export interface Elsewhere extends ExternalAd { verdict: 'linked' | 'same' | 'similar'; reasons: string[] }

/** «Похожие объекты» (backend services/similar.py): our object or a live outside ad that may be the same flat. */
export interface SimilarItem {
  key: string; kind: 'object' | 'ad'; property_id: number | null; listing_id: string | null;
  /** «наша база», «ss.ge», «myhome.ge», «конкурент · <канал>» … */
  where: string; competitor?: boolean; status?: string | null;
  /** same: почти точно тот же (ссылка, кадастр, 2+ общих фото, телефон + дом/этаж, отмечен дублем); maybe: похож, посмотрите */
  level: 'same' | 'maybe'; reasons: string[]; decided?: 'same' | 'different' | 'review' | null;
  /** the duplicate score (David 11-19): % from the evidence groups; ≥85 «дубль / почти точно», 65–85 «вероятный» */
  pct?: number; score?: number; level_text?: string;
  /** what agrees, what differs, the «почему» sentence; matched_photos: the candidate's photos that matched (lead the strip) */
  matched?: string[]; differs?: string[]; why?: string; matched_photos?: string[]; groups?: Record<string, number>;
  address?: string | null; district?: string | null; bedrooms?: number | null; area?: number | null; floor?: number | null;
  price_usd?: number | null; photos: string[]; url?: string | null; agent?: string | null; is_exclusive?: boolean;
  /** the object's card opens for this user (others' objects: closed, the reasons and the ad photos still show) */
  can_open?: boolean;
  /** «Похожие» of an object (Stanislav 11-24, «Где ещё выложен» merged in): linked — the object's own ad (first, «привязано»),
   * blocking — an exclusive's, publication closed until «Проверено: снято»; site — a MyHome / SS / Livo / Korter ad with
   * who posted it, «Попросили снять» and «Проверено: снято» */
  linked?: boolean; blocking?: boolean; site?: boolean; who?: string | null;
  asked?: { at: string; by?: string | null } | null; removed?: boolean;
}

export interface SimilarFlat {
  id: number; url?: string | null; address?: string | null; photo?: string | null; photos?: string[]; price_usd?: number | null; status?: string; archive_reason?: string | null;
  bedrooms?: number | null; area?: number | null; floor?: number | null;
  /** why it is listed: «тот же дом», «соседний корпус 20A», «рядом по улице, дом 16», «в 40 м» */
  reasons?: string[];
}

export type PropertyStatus =
  | 'new' | 'taken' | 'call_failed' | 'owner_confirmed' | 'agent_marked' | 'shoot_scheduled'
  | 'media_uploaded' | 'review' | 'returned' | 'published' | 'rented' | 'archived';

/** agent: the agent the owner belongs to (stage 6.5) — the agent of all his objects */
/** One of an owner's numbers (backend owners.phones): the first is the main one = phone. */
export interface PhoneRow { phone: string; note?: string | null }
export interface OwnerRef { id: number; name?: string | null; phone?: string | null; phones?: PhoneRow[] | null; is_agent?: boolean; agent?: UserRef | null }

/** The channel post fields of the old generator (backend services/properties.py POST_ONE / POST_MANY / POST_NUM), tags without '#'. */
export interface PostFields {
  deal?: 'Rent' | 'Sale'; prop_type?: string; metro?: string; building?: string; design?: string; condition?: string;
  heating?: string; bathrooms?: string; pets?: string; amenities?: string[]; periods?: string[];
  tenants?: number; deposit?: number; sale_price?: number; headline?: string; discount?: boolean;
  service?: string; completion?: string; // sale: the site's section (sale | new | commercial), a new building's completion
}

export interface Media { id: number; kind: 'photo' | 'video'; path: string; url?: string; room?: string | null; position?: number }

/** GET /geo/search: an OSM candidate (or the pasted Google Maps point) for the address field */
export interface GeoHit { label: string; lat: number; lng: number; district?: string | null }

export interface Property {
  /** «Сдан» typed by hand (old-base objects without a deal in the CRM): the lease end goes to the calendar */
  rent_from?: string | null; rent_to?: string | null; tenant_name?: string | null; tenant_phone?: string | null; tenant_tg?: string | null;
  /** exclusive object: the owner's signed contract PDF (not a post file) and the token of his signing page /sign/<token> */
  exclusive_contract?: { id: number; url: string; created_at: string } | null;
  /** the owner's passport / registry extract (private): staff and the object's agent only */
  /** the NAPR application the owner picked when signing (its page on naprweb.reestri.gov.ge) */
  registry_app?: { app_id: string; reg_number: string; date: string; type: string; url: string } | null;
  owner_docs?: Partial<Record<'owner_id_doc' | 'registry_extract', { id: number; url: string; created_at: string }>>;
  exclusive_sign_token?: string | null;
  /** «Без электронной подписи» (Irakli 11-18): the latest request to the operator; approved = the contract step done */
  no_esign?: { id: number; status: 'pending' | 'approved' | 'rejected'; reason: string | null; created_at: string;
    requested_by: { id: number | null; name: string | null }; decided_by: { id: number; name: string | null } | null;
    decided_at: string | null; comment: string | null; scan_url: string | null; promise_due?: string | null; dups?: DupsGate | null } | null;
  /** the exclusive's last duplicate search (backend similar.scan_exclusive): pending while the worker hasn't run it */
  duplicate_scan?: { n?: number; pending?: boolean; at?: string; trigger?: string;
    strong?: { key: string; where: string; property_id: number | null; listing_id: string | null; url: string | null; address: string | null; reasons: string[] }[] } | null;
  missing_owner_docs?: string[]; // exclusive: passport / extract still to upload (reminder, not a blocker)
  missing?: string[]; // what still blocks «Отправить оператору» (backend properties.missing_fields)
  photo_rooms?: string[]; // Управление → Настройки: the room tags offered under a photo
  room_picker?: boolean; // Управление → Настройки: the per-photo room tag (optional) is shown

  id: number;
  listing_id?: string | null;
  source_type?: string | null;
  source_url?: string | null;
  status: PropertyStatus;
  owner?: OwnerRef | null;
  owner_id?: number | null;
  owner_phone?: string | null;
  agent?: UserRef | null;
  agent_id?: number | null;
  taken_at?: string | null;
  /** full card: «Взят» from the feed with no action yet → when it goes back (Управление → Настройки) */
  idle_return_at?: string | null;
  call_attempts?: number;
  next_call_at?: string | null;
  shoot_at?: string | null;
  address?: string | null;
  district?: string | null;
  /** the address point the agent confirmed on the map (AddressField) */
  lat?: number | null; lng?: number | null;
  cadastral_code?: string | null;
  price?: number | null;
  currency?: string | null;
  bedrooms?: number | null;
  rooms?: number | null;
  area?: number | null;
  floor?: number | null;
  total_floors?: number | null;
  description?: string | null;
  is_exclusive?: boolean;
  checklist?: Record<string, boolean> | null;
  post_fields?: PostFields | null;
  site_hidden?: boolean;  // «Снять с сайта»: published, not on hge.ge
  ai_flags?: AiFlags | null;
  duplicate_of?: number | null;
  dup_check?: 'added' | 'exists' | null;
  review_comment?: string | null;
  reviewed_by?: number | null;
  reviewed_at?: string | null;
  published_at?: string | null;
  post_url?: string | null;
  media?: Media[];
  photos?: string[];
  /** list rows: the first own photo, else the origin ad's */
  photo?: string | null;
  /** list rows: own photos + videos */
  media_count?: number;
  listing?: (Listing & { urls?: string[] }) | null;
  /** full card only: our posts of the object (channel: 'tg' for now) */
  publications?: Publication[];
  /** full card only: the object's ads on other sites; url is null unless you may see the owner contacts */
  listings?: PropertyAd[];
  deals?: PropertyDeal[];
  /** exclusive objects: live outside ads → «Эксклюзив висит на …», publishing as exclusive is blocked */
  exclusive_conflict?: ExternalAd[];
  copies?: CopyAd[];
  /** stage 6: the operator's first approve / publish; after it locked_fields go through «Запрос оператору» for the agent */
  verified_at?: string | null;
  /** stage 10: «Собственник согласен показать клиентам» */
  fast_track_at?: string | null;
  locked_fields?: string[];
  /** published, by hand today: agents' left of 3 (null: staff, no limit); an agent's post edit goes to the operator */
  reposts_left?: number | null;
  reposts_limit?: number | null;
  post_moderated?: boolean;
  /** stage 7: «Новый объект из сделки — проверить» (typed in the deal form, not verified yet) */
  needs_check?: boolean;
  /** full card, staff and the object's agent: pending «Запросы оператору» */
  change_requests?: ChangeRequest[];
  /** PATCH / archive: the request this call created instead of applying (locked fields after verification) */
  change_request?: ChangeRequest | null;
  archive_reason?: string | null;
  archive_comment?: string | null;
  archived_at?: string | null;
  created_at?: string;
  updated_at?: string;
}

/** §12 (David 11-19): an exclusive without the e-signature after its duplicate search — clear = approved by itself,
 * waiting = 24 h for the contract and the other ads taken down (deadline), review = doubtful only, operator = re-checked
 * at the deadline and not clean: the operator decides. */
export interface DupsGate {
  state: 'clear' | 'waiting' | 'review' | 'operator'; at: string; deadline: string | null; received: boolean; n: number;
  items: { key: string; where: string; url: string | null; property_id: number | null; listing_id: string | null;
    address: string | null; status: string | null; level: 'confirmed' | 'probable' | 'doubtful'; pct: number | null; reasons: string[] }[];
}

export interface ChangeRequest {
  id: number; entity: string; entity_id: number; kind: 'edit' | 'archive' | 'transfer_owner' | 'delete' | 'no_esign';
  /** no_esign: the scan / photo of the paper contract the agent attached */
  scan_url?: string | null;
  /** no_esign: the duplicates gate (David 11-19 §12, backend similar.no_esign_gate) */
  dups?: DupsGate | null;
  status: 'pending' | 'approved' | 'rejected'; reason?: string | null;
  changes: { field: string; old: unknown; new: unknown }[];
  requested_by: { id: number | null; name: string | null }; decided_by?: { id: number; name: string | null } | null;
  decided_at?: string | null; decision_comment?: string | null; created_at: string;
  property?: { id: number; address?: string | null; status: PropertyStatus } | null;
  /** entity owner: a request from «Проверка по телефону», no object */
  owner?: { id: number; name?: string | null } | null;
}

/** GET /properties/:id/post: the channel caption built from the object (services.properties.post_text). */
export interface PostDraft { text: string; hashtags: string[]; channels: string[] }

export interface Publication { id: number; channel: string; status: 'draft' | 'published' | 'removed'; url?: string | null; message_id?: string | null; published_at?: string | null; removed_at?: string | null; /** the post could not be deleted from Telegram (repost / rented) */ delete_error?: string | null; /** the post went to the main channel: the bot can't post to its own one */ warning?: string | null; /** a hint to the operator (the object has no agent) */ note?: string | null; /** P0-4: how the post / site followed the last edit */ sync?: { ok: boolean; mode: 'edit' | 'repost'; at: string; site: boolean; error?: string | null } | null; sync_pending?: boolean }
export interface PropertyAd { listing_id: string; source?: string | null; status?: string | null; url?: string | null; price_usd?: number | null; first_seen?: string | null; last_seen?: string | null; origin: boolean; removed_checked_at?: string | null }
export interface PropertyDeal { id: number; status: string; deal_type?: string | null; price?: number | null; agent?: string | null; rent_from?: string | null; rent_to?: string | null; created_at?: string | null }

export interface EventItem {
  id: number | string;
  entity?: string;
  entity_id?: string;
  action: string;
  actor_id?: number | null;
  actor_label?: string | null;
  actor_name?: string | null;
  data?: Record<string, unknown> | null;
  text?: string | null;
  at: string;
}

export interface ClientProfile {
  country?: { code: string | null; name: string } | null;
  residents?: string;
  pets?: string[];
  terms?: string[];
  budget_max?: number | null;
  budget_min?: number | null;
  bedrooms?: number[];
  districts?: string[];
  pin?: { lat: number; lng: number } | null;
  radius_km?: number | null;
  move_in?: string | null;
  photos?: number;
}

export interface Client {
  id: number;
  name?: string | null;
  username?: string | null;
  phone?: string | null;
  tg_id?: number | null;
  lang?: string | null;
  profile: ClientProfile;
  profile_done?: number | boolean;
  created_at?: string | null;
  /** list: number of leads; detail: lead cards */
  leads?: number | Lead[];
  reactions?: { listing_id: string; reaction: string; created_at?: string | null; listing?: Listing | null }[];
  channel?: string | null;
  /** stage 8 card: «Сейчас: …», the timeline (newest first) and the refusals */
  status?: string;
  timeline?: ClientEvent[];
  refusals?: ClientRefusal[];
}

export type ClientEventType = 'profile' | 'search' | 'shown' | 'reaction' | 'lead' | 'message' | 'viewing' | 'refusal' | 'deal';
export interface ClientEvent {
  at: string | null;
  type: ClientEventType;
  action?: string | null;
  actor?: string | null;
  text: string;
  links: { listing_id?: string; property_id?: number; lead_id?: number; deal_id?: number };
}
export interface ClientRefusal {
  lead_id: number;
  listing_id?: string | null;
  property_id?: number | null;
  object: string;
  at?: string | null;
  by: 'client' | 'agent' | 'operator';
  by_name: string;
  reason?: string | null;
  note?: string | null;
  stage?: LeadStatus | null;
}
/** stage 10: active clients an object fits (agents get no names / ids) */
export interface Demand {
  count: number;
  active_days: number;
  pushed: number;
  fast_track_at?: string | null;
  can_fast_track: boolean;
  clients: { id?: number; name?: string | null; username?: string | null; lang?: string; profile: string; sent: boolean }[];
}

export type LeadStatus =
  | 'new' | 'operator_taken' | 'agent_assigned' | 'slots_sent' | 'time_chosen' | 'viewing_done'
  | 'contract' | 'deal_pending' | 'rented' | 'refused' | 'thinking';

export interface Slot { id: number; starts_at: string; chosen: boolean }

export interface Lead {
  id: number;
  client_id: number;
  client?: Client | null;
  listing_id?: string | null;
  listing?: Listing | null;
  property_id?: number | null;
  status: LeadStatus;
  operator?: UserRef | null;
  operator_id?: number | null;
  agent?: UserRef | null;
  agent_id?: number | null;
  request?: string | null;
  sla_stage?: 'operator_take' | 'agent_slots' | 'slots_to_client' | null;
  sla_due_at?: string | null;
  sla_window_min?: number | null;
  viewing_at?: string | null;
  contacts_shared_at?: string | null;
  contacts_visible?: boolean;
  owner?: { name?: string | null; phone?: string | null; phones?: PhoneRow[] | null; is_agent?: boolean } | null;
  client_outcome?: string | null;
  agent_outcome?: string | null;
  refusal_reason?: string | null;
  client_note?: string | null;
  archived_at?: string | null;
  deal_id?: number | null;
  created_at?: string | null;
  slots?: Slot[];
  history?: EventItem[];
  /** the lead's contract (GET /leads/{id} only): draft → signed → deal | closed_no_deal */
  contract?: ContractSummary | null;
}

export type ContractStatus = 'draft' | 'signed' | 'deal' | 'closed_no_deal';
export type ContractCloseReason = 'deal_failed' | 'client_changed_mind' | 'owner_refused' | 'other';
export interface ContractSummary {
  id: number;
  status: ContractStatus;
  status_label: string;
  /** false: a draft being filled (autosaved, no PDF yet) — «Черновик»; true + draft — «Сгенерирован» */
  has_pdf?: boolean;
  signed_at?: string | null;
  has_signed_pdf?: boolean;
  close_reason?: ContractCloseReason | null;
  close_reason_label?: string | null;
  closed_at?: string | null;
}
/** A stored contract (backend services/contracts.py). */
export interface Contract extends ContractSummary {
  kind: 'rent' | 'comm' | 'sale' | null;
  lang: 'GEO' | 'RU' | 'EN' | null;
  generated_at?: string | null;
  /** the form data changed after the last PDF: regenerate before signing */
  pdf_stale?: boolean;
  versions_count?: number;
  /** earlier PDFs kept on regeneration (GET /contracts/{id}/pdf?version=n) */
  versions?: { n: number; at: string | null; by: UserRef | null }[];
  updated_at?: string | null;
  lead_status?: string | null;
  /** the lead's deal while it is pending (deal_id comes with its confirm) */
  lead_deal_id?: number | null;
  deal_due_at?: string | null;  // signed: the deal is due by then, else the agent's CRM is locked (David 11-23)
  /** the wizard's CxData + _step/_dep/_end, _edits = clause edits (templates.ts CxEdits) (full payloads) */
  data?: Record<string, string | number | boolean | object | null> | null;
  title?: string | null;
  cadastral?: string | null;
  address?: string | null;
  client_name?: string | null;
  owner_name?: string | null;
  lead_id?: number | null;
  deal_id?: number | null;
  property_id?: number | null;
  created_by?: UserRef | null;
  created_at?: string | null;
  signed_by?: UserRef | null;
  close_comment?: string | null;
  closed_by?: UserRef | null;
  in_drive?: boolean;
  filename: string;
  share?: { path: string; url: string; expires_at: string } | null;
  /** electronic signing (backend services/esign.py): null until «Подписать электронно» */
  esign?: ContractESign | null;
  html?: string;
  /** «Отправить клиенту в Telegram» (11-13): the lead's client the userbot can reach; null = the agent types the recipient */
  client_tg?: { label: string } | null;
  sent_to_client?: { at: string; by: string; to: string; version: number | string; extract: boolean } | null;
}
export interface ContractDraftIn {
  id?: number | null; kind?: Contract['kind'] | ''; lang?: Contract['lang'] | ''; lead_id?: number | null; deal_id?: number | null; property_id?: number | null;
  data: Record<string, string | number | boolean | object>;
}
export interface ContractESign {
  complete: boolean;
  doc_sha256: string;
  /** path: the party's page /esign/<token> (null once both signed) */
  signers: { role: 'owner' | 'tenant'; label: string; path: string | null; signed_at: string | null; full_name: string | null }[];
}
/** GET /public/esign/{token}: what one party's signing page shows */
export interface ESignView {
  role: 'owner' | 'tenant';
  role_label: { ka: string; ru: string; en: string };
  contract_id: number;
  kind: NonNullable<Contract['kind']>;
  lang: NonNullable<Contract['lang']>;
  title?: string | null;
  address?: string | null;
  cadastral?: string | null;
  doc_sha256: string;
  prefill: { full_name: string; personal_id: string };
  signed_at: string | null;
  full_name: string | null;
  parties: { role: 'owner' | 'tenant'; label: { ka: string; ru: string; en: string }; signed: boolean }[];
  complete: boolean;
  /** the contract to read (null once this party signed) */
  html: string | null;
  /** the registry extract is saved with the contract: GET /public/esign/{token}/extract (11-13) */
  has_extract?: boolean;
}
export interface ContractIn {
  kind: NonNullable<Contract['kind']>; lang: NonNullable<Contract['lang']>; html: string; title?: string; cadastral?: string; address?: string;
  client_name?: string; owner_name?: string; lead_id?: number | null; deal_id?: number | null; property_id?: number | null;
  /** the wizard's CxData: the deal page prefills from the signed contract */
  data?: object;
}

/** GET /leads/{id}/deal-prefill: deal form fields from the signed contract (backend deals.prefill_from_contract) */
export interface DealPrefill {
  contract: ContractSummary | null;
  fields: {
    deal_type?: 'rent' | 'sale'; sub_type?: string | null; price?: number; address?: string; cadastral?: string;
    client_name?: string; owner_name?: string; client_birth?: string; owner_birth?: string; rent_from?: string; rent_to?: string;
    terms?: Partial<Record<'deposit_usd' | 'pay_day' | 'rent_duration_months' | 'transfer_date' | 'pet_deposit' | 'timestamp', string>>;
  };
}

/** GET /leads/{id}/contract: ContractWizard prefill (data keys = CxData). */
export interface LeadContract {
  lead_id: number;
  property_id?: number | null;
  deal_id?: number | null;
  type: 'rent' | 'comm' | 'sale';
  data: Record<string, string>;
  district?: string | null;
  client: { name?: string | null; phone?: string | null; username?: string | null };
  owner: { name?: string | null; phone?: string | null };
  contract?: ContractSummary | null;
}

export interface RecommendedAgent {
  agent: UserRef & { districts?: string[]; level?: number | null };
  score: number;
  reasons: string[];
  load?: number;
  recommended?: boolean;
}

export type DealStatus = 'pending' | 'confirmed' | 'cancelled';

export interface Deal {
  id: number;
  lead_id?: number | null;
  property_id?: number | null;
  agent_id: number;
  agent?: UserRef | null;
  recruit_id?: number | null;
  recruit?: UserRef | null;
  deal_type: 'rent' | 'sale';
  sub_type?: string | null;
  is_exclusive: boolean;
  is_rerented?: boolean;
  price: number;
  commission_pct?: number | null;
  commission_total?: number | null;
  platform_amount?: number | null;
  agent_amount?: number | null;
  recruit_pct?: number | null;
  recruit_amount?: number | null;
  client_src?: string | null;
  client_src_amount?: number | null;
  agent_level?: number | null;
  agent_deal_num?: number | null;
  scenario?: Scenario | null;
  distribution?: DistRow[] | null;
  cadastral?: string | null;
  ad_link?: string | null;
  address?: string | null;
  metro?: string | null;
  client_name?: string | null;
  client_phone?: string | null;
  client_tg?: string | null;
  owner_name?: string | null;
  owner_phone?: string | null;
  rent_from?: string | null;
  rent_to?: string | null;
  status: DealStatus;
  confirmed_at?: string | null;
  t14_date?: string | null;
  t14_status?: string | null;
  month?: string | null;
  source?: string | null;
  created_at?: string;
  days_left?: number | null;
  /** GET /deals/:id: the deal's object (stage 7) */
  property?: { id: number; address?: string | null; status: PropertyStatus; needs_check: boolean } | null;
  /** POST: «Объекта нет в базе» → the object is created from the form's fields */
  new_object?: boolean;
}

/** GET /properties/deal-search: the deal form's object picker; another agent's object comes `blocked`, without fields. */
export interface DealPick {
  id: number; address?: string | null; district?: string | null; status: PropertyStatus; bedrooms?: number | null;
  agent_tag?: string | null; needs_check: boolean; blocked?: string | null; agent_id?: number | null; lead_id?: number | null;
  can_open?: boolean; // «Открыть»: a card this user may open (11-16)
  fields: { address?: string; cadastral?: string; metro?: string; ad_link?: string; owner_name?: string; owner_phone?: string; is_exclusive?: boolean; price?: number } | null;
}

import type { DistRow, Scenario } from '../lib/scenarios';
export type { DistRow, Scenario };

export interface DealCalcIn {
  scenario?: Scenario | null;
  /** staff's manual distribution rows (sum 100) */
  split?: { who: string; role: string; pct: number }[] | null;
  price: number;
  commission_pct?: number;
  commission_total?: number | null;
  agent_level: number;
  is_exclusive?: boolean;
  recruit_pct?: number;
  client_src?: string | null;
  deal_type?: string;
  is_rerented?: boolean;
}

export interface DealCalcOut {
  commission_total: number;
  platform_amount: number;
  agent_amount: number;
  recruit_amount: number;
  client_src_amount: number;
  distribution?: DistRow[];
}

export interface Evaluation {
  id: number;
  deal_id: number;
  kind: 't0' | 't14';
  author: 'agent' | 'client';
  h2o_client?: number | null;
  h2o_owner?: number | null;
  h2o_process?: number | null;
  result?: 'clean' | 'dirty' | null;
  changes?: string | null;
  complaints?: boolean;
  complaints_text?: string | null;
  comment?: string | null;
  created_at?: string;
}

export type ReportKind = 'photo' | 'showing' | 'stickers' | 'daily' | 'general' | 'makefoto';

export interface Report {
  id: number;
  kind: ReportKind | string;
  author_id?: number | null;
  author?: UserRef | null;
  recruit_id?: number | null;
  recruit?: UserRef | null;
  mentor_id?: number | null;
  date?: string | null;
  data: Record<string, unknown>;
  created_at?: string;
  dup_check?: 'added' | 'exists' | null;
}

export interface CounterPair { done: number; plan: number }
export interface CounterRow {
  user_id: number;
  name: string;
  role?: Role | string;
  mentor_id?: number | null;
  photo: CounterPair;
  showing: CounterPair;
  stickers: CounterPair;
  rental: CounterPair;
}

export interface Owner {
  id: number;
  name?: string | null;
  phone?: string | null;
  phones?: PhoneRow[] | null;
  address?: string | null;
  link?: string | null;
  is_agent?: boolean;
  notes?: string | null;
  agent_id?: number | null;
  created_at?: string | null;
  properties_count?: number;
  properties?: Property[];
}

export interface TickerMessage { id: number; text: string; status?: string; created_at?: string }
export interface NewsItem { id: number; date?: string; text: string }

/** GET /userbot: the operator's Telegram account (the userbot process) and its QR login in progress. */
export interface UserbotStatus {
  configured: boolean; reachable?: boolean; enabled?: boolean; authorized?: boolean;
  me?: { id: number; username: string | null; name: string } | null;
  login?: { status: 'idle' | 'starting' | 'qr' | 'code' | 'password' | 'done' | 'expired' | 'error'; url?: string; qr_svg?: string; error?: string | null };
}

/** GET /sources/schedule: how often the parser runs a source; paid ones: $ per run + $ per hour of new posts (measured). */
export interface SourceSchedule {
  key: string; label: string; every_min: number;
  paid: { per_run: number; per_hour: number | null; spent_7d: number; runs_7d: number; posts_7d: number } | null;
}

export interface Source { id: number | string; name: string; key?: string; kind?: string | null; url?: string | null; enabled: boolean; last_run_at?: string | null; count?: number;
  /** competitor: «Конкурент» (its ads only in Объекты → База → Конкуренты); backfilled_at: its history loaded */
  options?: { competitor?: boolean; backfilled_at?: string; last_run?: string; last_error?: string | null; last_note?: string | null; [k: string]: unknown } }

export interface AgentStat {
  first_name?: string | null;
  last_name?: string | null;
  id: number;
  name: string;
  photo_url?: string | null;
  role?: Role;
  level?: number | null;
  exclusive_deals: number;
  deals_month?: number;
  deals_total?: number;
  next_level_at?: number | null;
  active_leads?: number;
  active_properties?: number;
  mentor_id?: number | null;
  activity?: AgentActivity;
}

/** «Активность агента», rolling `days`: score = Σ min(value/target, 1) × weight (backend analytics.ACTIVITY_*) */
export interface AgentActivity {
  score: number;
  new: number;
  active: number;
  deals: number;
  targets: { new: number; active: number; deals: number };
  weights: { new: number; active: number; deals: number };
  days: number;
  /** ISO date the window starts from while it is shorter than `days` (new CRM start 2026-11-13), else null */
  since?: string | null;
}

export interface Dashboard {
  deals_count?: number;
  deals_month?: number;
  platform_commission?: number;
  active_objects?: number;
  reposts?: number;
  leads_open?: number;
  sla_overdue?: number;
  top_agents?: AgentStat[];
  telegram_top?: { name: string; value: number }[];
  ticker?: TickerMessage[];
  funnel?: { properties?: Record<string, number>; leads?: Record<string, number> };
  metrics?: Record<string, boolean>;
  [key: string]: unknown;
}

export interface Cabinet {
  user?: User;
  month?: string;
  counters?: Partial<Record<'photo' | 'showing' | 'stickers' | 'rental', CounterPair>>;
  level?: { level: number; exclusive_deals: number; next_level_at?: number | null; to_next?: number | null };
  deals?: Deal[];
  properties?: Property[];
  leads?: Lead[];
  viewings?: Lead[];
  expiring?: Deal[];
  month_summary?: { deals: number; agent_amount: number; commission: number };
  /** last 12 months, newest first (backend api/people.py _monthly) */
  monthly?: { month: string; deals: number; rentals: number; earned: number; platform: number; commission: number; added: number }[];
  /** objects whose lease (rent_to) ends within 60 days or ended in the last 14 */
  expiring_leases?: { id: number; address?: string | null; district?: string | null; status: PropertyStatus; rent_to: string; tenant_name?: string | null }[];
}

export type Settings = Record<string, unknown>;

export interface AppConfig { bot_username?: string; public_url?: string; maptiler_key?: string; mock?: boolean; bot_id?: string }

export interface WeeklyListings { total: number; week_start: string; by_agent: Record<string, number>; top_agents: { name: string; count: number }[] }
/** GET /api/analytics/listings */
export interface ListingsStats {
  listings: { total: number; avg_price: number; by_district: { district: string; count: number; avg_price: number; min_price: number; max_price: number }[]; by_agent: Record<string, number>; by_rooms: Record<string, number> };
  active: { total: number; avg_price: number; excl_pct: number; by_rooms: Record<string, number>; top_agents: { name: string; count: number }[] };
  weekly: { current: WeeklyListings; last_week: WeeklyListings; week_start: string };
}

/** «Дни рождения» on «Главная»: active employees, today .. +7 days; age for admins only */
export interface Birthday { id: number; name: string; photo_url?: string | null; day: number; month: number; days_left: number; age?: number | null }

export type InviteStatus = 'pending' | 'accepted' | 'expired' | 'revoked';
export interface Invite {
  id: number; role: Role; level: number | null; agent_tag: string | null; districts: string[]; works_as_agent: boolean;
  note: string | null; status: InviteStatus; created_by: string | null; created_at: string; expires_at: string;
  used_at: string | null; used_by: { id: number; name: string } | null; bot_link: string | null; web_link: string;
}
export interface InviteInfo { status: InviteStatus; role: Role; invited_by: string | null; expires_at: string }

/** GET /analytics/site: the hge.ge counter report (backend services/site_analytics.py), superadmins only. */
export interface SiteTotals {
  visitors: number; newVisitors: number; sessions: number; pageviews: number; listingViews: number;
  contacts: number; contactSessions: number; conversion: number; shares: number; favs: number;
}
export interface SiteFlow { name: string; source?: string; sessions: number; contacts: number; conversion: number }
export interface SiteListing { id: string; service: string; agent: string; views: number; viewers: number; contacts: number; shares: number; favs: number; conversion: number }
export interface SiteAgent { name: string; listings: number; views: number; contacts: number; conversion: number }
export interface SiteCount { name: string; n: number }
export interface SiteError { name: string; n: number; sessions: number; page: string; device: string; last: number }
export interface SiteReport {
  period: { from: number; to: number; days: number };
  totals: SiteTotals;
  prev: SiteTotals;
  daily: { d: string; visitors: number; sessions: number; contacts: number; views: number }[];
  contactsBy: Record<string, number>;
  sources: SiteFlow[];
  campaigns: SiteFlow[];
  listings: SiteListing[];
  bestListings: SiteListing[];
  noResponse: SiteListing[];
  agents: SiteAgent[];
  searches: SiteCount[];
  zeroSearches: SiteCount[];
  sharesBy: Record<string, number>;
  socialBy: Record<string, number>;
  devices: Record<string, number>;
  langs: Record<string, number>;
  themes: Record<string, number>;
  errors: SiteError[];
  perf: { loadMedian: number; loadP75: number; lcpMedian: number; lcpP75: number; n: number; byDevice: Record<string, { median: number; p75: number; n: number }> };
}

/** «Продажа» (sale_objects) and «Авто» (cars): the objects of the site hge.ge besides rent (backend api/offers.py). */
export type OfferKind = 'sale' | 'car';
export type OfferStatus = 'draft' | 'published' | 'archived';
export interface Offer {
  id: number; item_id: string; public: boolean; status: OfferStatus; title: string; description: string | null;
  price: number | null; currency: string; lat: number | null; lng: number | null; is_exclusive: boolean;
  photos: string[]; video: string | null; post_url: string | null; site_id: string | null; agent_id: number | null;
  published_at: string | null; created_at: string; updated_at: string;
  [field: string]: unknown;  // the kind's own columns (service, rooms, … / deal, year, …)
}

export interface LlmSum { calls: number; prompt: number; completion: number; usd: number; estimated: boolean; unpriced: string[];
  models: { model: string; calls: number; tokens: number; usd: number }[] }
export interface AiBalance { balance_usd?: number; used_usd?: number; key_used_usd?: number | null; key_limit_usd?: number | null;
  key_remaining_usd?: number | null; error?: string }
/** AI spend by what the call was for (bot/llm.py PURPOSES), the costliest first; per_search_usd: search_* $ / client searches. */
export interface LlmPurposes { rows: { purpose: string; calls: number; tokens: number; completion: number; usd: number }[];
  searches: number; per_search_usd: number | null }
/** One Apify key from the Apify API: plan, usage cycle (cycle_end = reset), $ per day, $ per source (actor runs of the cycle). */
export interface ApifyAccount { tail: string; masked?: string; plan?: string | null; created_at?: string | null; cycle_start?: string | null;
  cycle_end: string | null; used_usd: number | null; limit_usd: number | null; days?: { date: string; usd: number }[];
  by_source?: { source: string; runs: number; usd: number }[]; exhausted?: boolean; exhausted_since?: string | null; error: string | null }
export interface Spend {
  /** today / week: Apify's own daily usage of all keys; runs_week: the parser's log, run counts only. */
  apify: { today_usd: number; week_usd: number; runs_week: Record<string, number>; accounts: ApifyAccount[] };
  ai: { mode: string; provider: string; base_url: string; model: string; today: LlmSum; week: LlmSum; month: LlmSum; balance: AiBalance | null;
    purposes: { today: LlmPurposes; week: LlmPurposes; month: LlmPurposes } };
}
/** value: settings (URL, model) in full, secrets masked (first 4 … last 4); the full secret only via /keys/{name}/value. */
export interface IntegrationKey { name: string; title: string | null; note: string | null; source: 'crm' | 'env' | null; secret: boolean;
  value: string | null; changed_at: string | null; changed_by: string | null }
export interface KeyCheck { label: string; ok: boolean; ms: number | null; error: string | null }
