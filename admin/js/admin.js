/**
 * こころのメェ～る便 運営管理コンソール（admin/js/admin.js）
 * - ユーザー向けフロントエンド（js/）とは完全に隔離された独立スクリプト。
 * - X-Admin-Key 認証（sessionStorage保持・タブ終了で自動破棄）＋ デモプレビュー対応。
 * - C（サイドバー運営コンソール）× B（BAN審査2ペイン）× A（一覧テーブル＋右スライド詳細）統合実装。
 */
(function () {
  'use strict';

  const STORAGE_API_KEY = 'kokoro_admin_api_key';
  const STORAGE_API_BASE = 'kokoro_admin_api_base';
  const STORAGE_DEMO_MODE = 'kokoro_admin_demo_mode';

  const VIEW_TITLES = {
    overview: '概要',
    'ban-queue': 'BAN審査キュー',
    users: 'ユーザー一覧',
    penalties: '通報・ペナルティログ',
    letters: '出品監視',
    system: 'システム管理',
  };

  const TRUST_LEVEL_META = {
    good: { label: '正常', badgeClass: 'badge-ok', fillClass: 'fill-good' },
    ai_restricted: { label: 'AI制限中', badgeClass: 'badge-warn', fillClass: 'fill-warn' },
    feature_restricted: { label: '機能制限中', badgeClass: 'badge-orange', fillClass: 'fill-orange' },
    ban_review_pending: { label: 'BAN審査待ち', badgeClass: 'badge-danger-pulse', fillClass: 'fill-danger' },
    banned: { label: 'BAN済み', badgeClass: 'badge-banned', fillClass: 'fill-danger' },
    deleted: { label: '退会済み', badgeClass: 'badge-muted', fillClass: 'fill-danger' },
  };

  const state = {
    apiBase:
      sessionStorage.getItem(STORAGE_API_BASE) ||
      (window.location.hostname === 'localhost'
        ? 'http://localhost:8000'
        : 'http://127.0.0.1:8000'),
    adminKey: sessionStorage.getItem(STORAGE_API_KEY) || '',
    demoMode: sessionStorage.getItem(STORAGE_DEMO_MODE) === '1',
    currentView: 'overview',
    summary: null,
    banCandidates: [],
    selectedCandidateCode: null,
    selectedCandidateDetail: null,
    users: [],
    penalties: [],
    letters: [],
    system: null,
    drawerUserCode: null,
    drawerUserDetail: null,
    modalHandler: null,
    modalRequireCode: '',
    modalRequireInput: false,
  };

  // ---------- デモデータ（サーバー未接続時のUI確認用） ----------
  let demoDb = null;

  function initDemoDb() {
    const nowIso = new Date().toISOString();
    const hourAgo = new Date(Date.now() - 3600 * 1000).toISOString();
    const dayAgo = new Date(Date.now() - 86400 * 1000).toISOString();
    const weekAgo = new Date(Date.now() - 7 * 86400 * 1000).toISOString();

    demoDb = {
      ai_analysis_enabled: true,
      users: [
        {
          user_code: 'M000101',
          nickname: 'テスト悪質ユーザーA',
          email: 'bad_a@example.com',
          user_point: 120,
          rank_name: 'Lv1',
          has_active_subscription: false,
          trust_score: 0,
          trust_level: 'ban_review_pending',
          is_ai_restricted: true,
          is_feature_restricted: true,
          is_banned: false,
          has_ban_review_pending: true,
          is_deleted: false,
          report_count: 2,
          active_letter_count: 1,
          created_at: weekAgo,
          introduction: 'デモ用アカウント（BAN審査待ち）',
          matching_count: 4,
          review_count: 2,
          average_rating: 1.5,
        },
        {
          user_code: 'M000102',
          nickname: 'スパム疑惑ユーザーB',
          email: 'spam_b@example.com',
          user_point: 350,
          rank_name: 'Lv2',
          has_active_subscription: false,
          trust_score: 35,
          trust_level: 'feature_restricted',
          is_ai_restricted: true,
          is_feature_restricted: true,
          is_banned: false,
          has_ban_review_pending: false,
          is_deleted: false,
          report_count: 2,
          active_letter_count: 0,
          created_at: weekAgo,
          introduction: 'デモ用アカウント（機能制限中）',
          matching_count: 3,
          review_count: 1,
          average_rating: 2.0,
        },
        {
          user_code: 'M000103',
          nickname: 'さくら',
          email: 'sakura@example.com',
          user_point: 980,
          rank_name: 'Lv3',
          has_active_subscription: true,
          trust_score: 100,
          trust_level: 'good',
          is_ai_restricted: false,
          is_feature_restricted: false,
          is_banned: false,
          has_ban_review_pending: false,
          is_deleted: false,
          report_count: 0,
          active_letter_count: 1,
          created_at: dayAgo,
          introduction: 'ゆっくりお話を聞くのが好きです。',
          matching_count: 12,
          review_count: 10,
          average_rating: 4.9,
        },
        {
          user_code: 'M000104',
          nickname: '凍結済みユーザーC',
          email: 'banned_c@example.com',
          user_point: 0,
          rank_name: 'Lv1',
          has_active_subscription: false,
          trust_score: 0,
          trust_level: 'banned',
          is_ai_restricted: true,
          is_feature_restricted: true,
          is_banned: true,
          has_ban_review_pending: false,
          is_deleted: false,
          report_count: 3,
          active_letter_count: 0,
          created_at: weekAgo,
          introduction: null,
          matching_count: 1,
          review_count: 1,
          average_rating: 1.0,
        },
      ],
      penalties: [
        {
          penalty_code: 'PNREV00001',
          user_code: 'M000101',
          nickname: 'テスト悪質ユーザーA',
          penalty_type: 5,
          penalty_type_label: '運営BAN審査待ち（運営へ通知済み）',
          reason: '[運営通知|0pt] 品性値が0以下に低下したため、運営へBAN審査を通知しました。',
          status: 1,
          status_label: '有効',
          start_at: nowIso,
          end_at: null,
          created_at: nowIso,
        },
        {
          penalty_code: 'PNRPT00002',
          user_code: 'M000101',
          nickname: 'テスト悪質ユーザーA',
          penalty_type: 1,
          penalty_type_label: '通報記録・警告',
          reason: '[通報:severe|-50pt|by:M000103] 重大な規約違反・危険行為: 外部サイトへの悪質な勧誘と暴言がありました。',
          status: 1,
          status_label: '有効',
          start_at: hourAgo,
          end_at: null,
          created_at: hourAgo,
        },
        {
          penalty_code: 'PNRPT00001',
          user_code: 'M000101',
          nickname: 'テスト悪質ユーザーA',
          penalty_type: 1,
          penalty_type_label: '通報記録・警告',
          reason: '[通報:severe|-50pt|by:M000102] 重大な規約違反・危険行為: 個人情報の執拗な要求がありました。',
          status: 1,
          status_label: '有効',
          start_at: dayAgo,
          end_at: null,
          created_at: dayAgo,
        },
        {
          penalty_code: 'PNRES00001',
          user_code: 'M000102',
          nickname: 'スパム疑惑ユーザーB',
          penalty_type: 3,
          penalty_type_label: '主要機能利用制限（出品・購入・チャット・AI停止）',
          reason: '[自動制限|0pt] 品性値が40以下（現在35）に低下したため14日間制限しました。',
          status: 1,
          status_label: '有効',
          start_at: dayAgo,
          end_at: null,
          created_at: dayAgo,
        },
        {
          penalty_code: 'PNBAN00001',
          user_code: 'M000104',
          nickname: '凍結済みユーザーC',
          penalty_type: 4,
          penalty_type_label: 'アカウントBAN（運営手動・永久利用停止）',
          reason: '[運営手動BAN|0pt] 複数ユーザーからの詐欺通報を確認したため永久利用停止。',
          status: 1,
          status_label: '有効',
          start_at: weekAgo,
          end_at: null,
          created_at: weekAgo,
        },
      ],
      letters: [
        {
          letter_id: 901,
          seller_code: 'M000101',
          seller_nickname: 'テスト悪質ユーザーA',
          category_code: 'E02',
          category_name: '怒',
          title: '外部連絡先を交換したい人募集',
          content: 'デモ用の規約違反疑いの出品サンプルです。運営権限で強制停止を試せます。',
          desired_duration: 15,
          point: 200,
          status: 1,
          status_label: '出品中',
          created_at: hourAgo,
        },
        {
          letter_id: 902,
          seller_code: 'M000103',
          seller_nickname: 'さくら',
          category_code: 'E04',
          category_name: '楽',
          title: '最近ハマっている映画について話したい！',
          content: '週末に観た映画が最高だったので、同じ趣味の方と楽しくお話ししたいです。',
          desired_duration: 20,
          point: 100,
          status: 1,
          status_label: '出品中',
          created_at: dayAgo,
        },
      ],
    };
  }

  // ---------- DOM参照 ----------
  const el = {
    authGate: document.getElementById('authGate'),
    authForm: document.getElementById('authForm'),
    authApiBase: document.getElementById('authApiBase'),
    authAdminKey: document.getElementById('authAdminKey'),
    authError: document.getElementById('authError'),
    authSubmitBtn: document.getElementById('authSubmitBtn'),
    authDemoBtn: document.getElementById('authDemoBtn'),
    appShell: document.getElementById('appShell'),
    sidebar: document.getElementById('sidebar'),
    toggleSidebarBtn: document.getElementById('toggleSidebarBtn'),
    logoutBtn: document.getElementById('logoutBtn'),
    viewTitle: document.getElementById('viewTitle'),
    lastUpdated: document.getElementById('lastUpdated'),
    globalSearchInput: document.getElementById('globalSearchInput'),
    connectionPill: document.getElementById('connectionPill'),
    refreshBtn: document.getElementById('refreshBtn'),
    navItems: [...document.querySelectorAll('.nav-item')],
    views: [...document.querySelectorAll('.view')],
    navBadgeBanQueue: document.getElementById('navBadgeBanQueue'),
    navBadgeUsers: document.getElementById('navBadgeUsers'),
    navBadgeLetters: document.getElementById('navBadgeLetters'),

    // 概要
    kpiCardBanQueue: document.getElementById('kpiCardBanQueue'),
    kpiBanQueue: document.getElementById('kpiBanQueue'),
    kpiRestricted: document.getElementById('kpiRestricted'),
    kpiBanned: document.getElementById('kpiBanned'),
    kpiUsers: document.getElementById('kpiUsers'),
    kpiSubsSub: document.getElementById('kpiSubsSub'),
    kpiLetters: document.getElementById('kpiLetters'),
    kpiCardLetters: document.getElementById('kpiCardLetters'),
    kpiCardAi: document.getElementById('kpiCardAi'),
    kpiAiStatus: document.getElementById('kpiAiStatus'),
    kpiAiUsageSub: document.getElementById('kpiAiUsageSub'),
    overviewRecentBody: document.getElementById('overviewRecentBody'),
    overviewSeeAllPenalties: document.getElementById('overviewSeeAllPenalties'),

    // BAN審査2ペイン
    triageCountLabel: document.getElementById('triageCountLabel'),
    triageList: document.getElementById('triageList'),
    triageEmptyState: document.getElementById('triageEmptyState'),
    triageDetailContent: document.getElementById('triageDetailContent'),
    triageNickname: document.getElementById('triageNickname'),
    triageUserCode: document.getElementById('triageUserCode'),
    triageMeta: document.getElementById('triageMeta'),
    triageTrustScore: document.getElementById('triageTrustScore'),
    triageReportCount: document.getElementById('triageReportCount'),
    triageLetterCount: document.getElementById('triageLetterCount'),
    triagePoint: document.getElementById('triagePoint'),
    triageTradeStat: document.getElementById('triageTradeStat'),
    triagePenaltyList: document.getElementById('triagePenaltyList'),
    triageLetterList: document.getElementById('triageLetterList'),
    triageReasonInput: document.getElementById('triageReasonInput'),
    triageDismissBtn: document.getElementById('triageDismissBtn'),
    triageBanBtn: document.getElementById('triageBanBtn'),

    // ユーザー一覧
    userSearchInput: document.getElementById('userSearchInput'),
    userStatusFilter: document.getElementById('userStatusFilter'),
    userSubFilter: document.getElementById('userSubFilter'),
    userSortSelect: document.getElementById('userSortSelect'),
    exportUsersCsvBtn: document.getElementById('exportUsersCsvBtn'),
    usersCountLabel: document.getElementById('usersCountLabel'),
    usersTableBody: document.getElementById('usersTableBody'),

    // ペナルティログ
    penaltySearchInput: document.getElementById('penaltySearchInput'),
    penaltyTypeFilter: document.getElementById('penaltyTypeFilter'),
    penaltyStatusFilter: document.getElementById('penaltyStatusFilter'),
    penaltiesCountLabel: document.getElementById('penaltiesCountLabel'),
    penaltiesTableBody: document.getElementById('penaltiesTableBody'),

    // 出品監視
    letterSearchInput: document.getElementById('letterSearchInput'),
    letterStatusFilter: document.getElementById('letterStatusFilter'),
    lettersCountLabel: document.getElementById('lettersCountLabel'),
    lettersTableBody: document.getElementById('lettersTableBody'),

    // システム管理
    sysAiBadge: document.getElementById('sysAiBadge'),
    sysAiUsageText: document.getElementById('sysAiUsageText'),
    sysAiUsageBar: document.getElementById('sysAiUsageBar'),
    sysGeminiModel: document.getElementById('sysGeminiModel'),
    sysGeminiKeyBadge: document.getElementById('sysGeminiKeyBadge'),
    sysToggleAiBtn: document.getElementById('sysToggleAiBtn'),
    sysQuotaList: document.getElementById('sysQuotaList'),
    sysThresholdList: document.getElementById('sysThresholdList'),

    // 右スライドドロワー
    drawerBackdrop: document.getElementById('drawerBackdrop'),
    userDrawer: document.getElementById('userDrawer'),
    closeDrawerBtn: document.getElementById('closeDrawerBtn'),
    drawerNickname: document.getElementById('drawerNickname'),
    drawerUserCode: document.getElementById('drawerUserCode'),
    drawerStatusBadge: document.getElementById('drawerStatusBadge'),
    drawerEmail: document.getElementById('drawerEmail'),
    drawerTrustScore: document.getElementById('drawerTrustScore'),
    drawerTrustBar: document.getElementById('drawerTrustBar'),
    drawerPoint: document.getElementById('drawerPoint'),
    drawerRankPlan: document.getElementById('drawerRankPlan'),
    drawerMatchingCount: document.getElementById('drawerMatchingCount'),
    drawerRating: document.getElementById('drawerRating'),
    drawerActionButtons: document.getElementById('drawerActionButtons'),
    drawerIntro: document.getElementById('drawerIntro'),
    drawerPenaltyList: document.getElementById('drawerPenaltyList'),
    drawerLetterList: document.getElementById('drawerLetterList'),

    // 確認モーダル
    actionModal: document.getElementById('actionModal'),
    actionModalForm: document.getElementById('actionModalForm'),
    actionModalTitle: document.getElementById('actionModalTitle'),
    actionModalDesc: document.getElementById('actionModalDesc'),
    actionModalInputWrap: document.getElementById('actionModalInputWrap'),
    actionModalInputLabel: document.getElementById('actionModalInputLabel'),
    actionModalInput: document.getElementById('actionModalInput'),
    actionModalCodeWrap: document.getElementById('actionModalCodeWrap'),
    actionModalCodeLabel: document.getElementById('actionModalCodeLabel'),
    actionModalCodeInput: document.getElementById('actionModalCodeInput'),
    actionModalError: document.getElementById('actionModalError'),
    actionModalClose: document.getElementById('actionModalClose'),
    actionModalCancel: document.getElementById('actionModalCancel'),
    actionModalConfirm: document.getElementById('actionModalConfirm'),

    toastContainer: document.getElementById('toastContainer'),
  };

  // ---------- ユーティリティ ----------
  function esc(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatDateTime(iso) {
    if (!iso) return '-';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    const hh = String(d.getHours()).padStart(2, '0');
    const mm = String(d.getMinutes()).padStart(2, '0');
    return `${y}/${m}/${day} ${hh}:${mm}`;
  }

  function formatDateOnly(iso) {
    if (!iso) return '-';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso).slice(0, 10);
    return `${d.getFullYear()}/${String(d.getMonth() + 1).padStart(2, '0')}/${String(d.getDate()).padStart(2, '0')}`;
  }

  function showToast(message, type) {
    const node = document.createElement('div');
    node.className = `toast ${type === 'error' ? 'toast-error' : type === 'ok' ? 'toast-ok' : ''}`;
    node.textContent = message;
    el.toastContainer.appendChild(node);
    window.setTimeout(() => {
      node.remove();
    }, 3400);
  }

  function trustBadgeHtml(level) {
    const meta = TRUST_LEVEL_META[level] || TRUST_LEVEL_META.good;
    return `<span class="badge ${meta.badgeClass}">${esc(meta.label)}</span>`;
  }

  function trustFillClass(score, level) {
    if (level === 'banned' || level === 'ban_review_pending' || score <= 0) return 'fill-danger';
    if (level === 'feature_restricted' || score <= 40) return 'fill-orange';
    if (level === 'ai_restricted' || score <= 70) return 'fill-warn';
    return 'fill-good';
  }

  function penaltyTypeBadgeHtml(type, label) {
    let cls = 'badge-muted';
    if (type === 1) cls = 'badge-warn';
    else if (type === 2) cls = 'badge-warn';
    else if (type === 3) cls = 'badge-orange';
    else if (type === 4) cls = 'badge-banned';
    else if (type === 5) cls = 'badge-danger-pulse';
    return `<span class="badge ${cls}">${esc(label)}</span>`;
  }

  function letterStatusBadgeHtml(statusVal, label) {
    let cls = 'badge-muted';
    if (statusVal === 1) cls = 'badge-ok';
    else if (statusVal === 2) cls = 'badge-warn';
    else if (statusVal === 4) cls = 'badge-danger';
    return `<span class="badge ${cls}">${esc(label)}</span>`;
  }

  // ---------- API通信（Live API / Demo Mode 透過切替） ----------
  async function apiRequest(path, options) {
    const opts = options || {};
    if (state.demoMode) {
      return handleDemoRequest(path, opts);
    }

    const headers = Object.assign(
      { 'X-Admin-Key': state.adminKey },
      opts.headers || {}
    );
    let body = opts.body;
    if (body !== undefined && body !== null && typeof body !== 'string') {
      headers['Content-Type'] = 'application/json';
      body = JSON.stringify(body);
    }

    let response;
    try {
      response = await fetch(`${state.apiBase}${path}`, {
        method: opts.method || 'GET',
        headers,
        body,
      });
    } catch (_err) {
      throw new Error('サーバーに接続できませんでした。FastAPI の起動と CORS 設定を確認してください。');
    }

    let data = null;
    try {
      data = await response.json();
    } catch (_err) {
      data = null;
    }

    if (!response.ok) {
      const detail =
        data && typeof data.detail === 'string'
          ? data.detail
          : Array.isArray(data && data.detail) && data.detail[0] && data.detail[0].msg
            ? data.detail[0].msg.replace(/^Value error,\s*/i, '')
            : `APIエラー（HTTP ${response.status}）`;
      const err = new Error(detail);
      err.status = response.status;
      throw err;
    }
    return data;
  }

  function handleDemoRequest(path, opts) {
    if (!demoDb) initDemoDb();
    const method = (opts.method || 'GET').toUpperCase();
    const [pathname, queryStr] = path.split('?');
    const params = new URLSearchParams(queryStr || '');

    if (pathname === '/api/admin/summary') {
      const activeUsers = demoDb.users.filter((u) => !u.is_deleted);
      return Promise.resolve({
        total_users: demoDb.users.length,
        active_users: activeUsers.length,
        deleted_users: demoDb.users.length - activeUsers.length,
        ban_review_pending_count: demoDb.users.filter((u) => u.has_ban_review_pending).length,
        restricted_users_count: demoDb.users.filter(
          (u) => !u.is_banned && (u.is_ai_restricted || u.is_feature_restricted)
        ).length,
        banned_users_count: demoDb.users.filter((u) => u.is_banned).length,
        active_subscriptions_count: demoDb.users.filter((u) => u.has_active_subscription).length,
        active_letters_count: demoDb.letters.filter((l) => l.status === 1).length,
        total_reports_count: demoDb.penalties.filter((p) => p.penalty_type === 1).length,
        ai_analysis_enabled: demoDb.ai_analysis_enabled,
        ai_global_daily_used: 42,
        ai_global_daily_limit: 1000,
        recent_penalties: demoDb.penalties.slice(0, 10),
      });
    }

    if (pathname === '/api/admin/ban-candidates') {
      const cands = demoDb.users
        .filter((u) => u.has_ban_review_pending && !u.is_banned)
        .map((u) => {
          const rev = demoDb.penalties.find(
            (p) => p.user_code === u.user_code && p.penalty_type === 5 && p.status === 1
          );
          const rep = demoDb.penalties.find(
            (p) => p.user_code === u.user_code && p.penalty_type === 1 && p.status === 1
          );
          return {
            user_code: u.user_code,
            nickname: u.nickname,
            email: u.email,
            trust_score: u.trust_score,
            report_count: u.report_count,
            active_letter_count: u.active_letter_count,
            review_penalty_code: rev ? rev.penalty_code : 'PNREV00001',
            review_requested_at: rev ? rev.created_at : u.created_at,
            latest_report_reason: rep ? rep.reason : null,
          };
        });
      return Promise.resolve(cands);
    }

    if (pathname === '/api/admin/users') {
      let list = demoDb.users.slice();
      const q = (params.get('q') || '').trim().toLowerCase();
      const statusF = params.get('status') || 'all';
      const subF = params.get('subscription') || 'all';
      const sort = params.get('sort') || 'trust_asc';
      if (q) {
        list = list.filter(
          (u) =>
            u.user_code.toLowerCase().includes(q) ||
            u.nickname.toLowerCase().includes(q) ||
            u.email.toLowerCase().includes(q)
        );
      }
      if (statusF !== 'all') {
        if (statusF === 'restricted') {
          list = list.filter((u) => u.is_ai_restricted || u.is_feature_restricted || u.is_banned);
        } else {
          list = list.filter((u) => u.trust_level === statusF);
        }
      }
      if (subF === 'premium') list = list.filter((u) => u.has_active_subscription);
      if (subF === 'free') list = list.filter((u) => !u.has_active_subscription);
      if (sort === 'trust_asc') list.sort((a, b) => a.trust_score - b.trust_score);
      else if (sort === 'reports_desc') list.sort((a, b) => b.report_count - a.report_count);
      else if (sort === 'points_desc') list.sort((a, b) => b.user_point - a.user_point);
      return Promise.resolve(list);
    }

    const userDetailMatch = pathname.match(/^\/api\/admin\/users\/([^/]+)$/);
    if (userDetailMatch && method === 'GET') {
      const code = decodeURIComponent(userDetailMatch[1]);
      const u = demoDb.users.find((x) => x.user_code === code);
      if (!u) return Promise.reject(new Error('ユーザーが見つかりません'));
      return Promise.resolve({
        ...u,
        penalty_history: demoDb.penalties.filter((p) => p.user_code === code),
        letters: demoDb.letters.filter((l) => l.seller_code === code),
      });
    }

    const banMatch = pathname.match(/^\/api\/admin\/users\/([^/]+)\/ban$/);
    if (banMatch && method === 'POST') {
      const code = decodeURIComponent(banMatch[1]);
      const u = demoDb.users.find((x) => x.user_code === code);
      if (!u) return Promise.reject(new Error('ユーザーが見つかりません'));
      u.is_banned = true;
      u.has_ban_review_pending = false;
      u.trust_level = 'banned';
      demoDb.penalties.forEach((p) => {
        if (p.user_code === code && p.penalty_type === 5 && p.status === 1) {
          p.status = 2;
          p.status_label = '解除済';
        }
      });
      demoDb.penalties.unshift({
        penalty_code: `PNBAN${Math.floor(10000 + Math.random() * 89999)}`,
        user_code: code,
        nickname: u.nickname,
        penalty_type: 4,
        penalty_type_label: 'アカウントBAN（運営手動・永久利用停止）',
        reason: `[運営手動BAN|0pt] ${(opts.body && opts.body.reason) || ''}`,
        status: 1,
        status_label: '有効',
        start_at: new Date().toISOString(),
        end_at: null,
        created_at: new Date().toISOString(),
      });
      return Promise.resolve({ user_code: code, is_banned: true, message: `会員 ${code} を手動BANしました（デモ）` });
    }

    const unbanMatch = pathname.match(/^\/api\/admin\/users\/([^/]+)\/unban$/);
    if (unbanMatch && method === 'POST') {
      const code = decodeURIComponent(unbanMatch[1]);
      const u = demoDb.users.find((x) => x.user_code === code);
      if (!u) return Promise.reject(new Error('ユーザーが見つかりません'));
      u.is_banned = false;
      u.trust_level = u.trust_score <= 40 ? 'feature_restricted' : 'good';
      demoDb.penalties.forEach((p) => {
        if (p.user_code === code && p.penalty_type === 4 && p.status === 1) {
          p.status = 2;
          p.status_label = '解除済';
        }
      });
      return Promise.resolve({ user_code: code, is_banned: false, message: `会員 ${code} のBANを解除しました（デモ）` });
    }

    const dismissMatch = pathname.match(/^\/api\/admin\/users\/([^/]+)\/dismiss-ban-review$/);
    if (dismissMatch && method === 'POST') {
      const code = decodeURIComponent(dismissMatch[1]);
      const u = demoDb.users.find((x) => x.user_code === code);
      if (!u) return Promise.reject(new Error('ユーザーが見つかりません'));
      u.has_ban_review_pending = false;
      u.trust_level = u.is_feature_restricted ? 'feature_restricted' : 'good';
      demoDb.penalties.forEach((p) => {
        if (p.user_code === code && p.penalty_type === 5 && p.status === 1) {
          p.status = 2;
          p.status_label = '解除済';
        }
      });
      return Promise.resolve({ message: `会員 ${code} のBAN審査を見送りました（デモ）`, target_id: code });
    }

    if (pathname === '/api/admin/penalties') {
      let list = demoDb.penalties.slice();
      const q = (params.get('q') || '').trim().toLowerCase();
      const pt = params.get('penalty_type');
      const st = params.get('status');
      if (pt) list = list.filter((p) => String(p.penalty_type) === pt);
      if (st) list = list.filter((p) => String(p.status) === st);
      if (q) {
        list = list.filter(
          (p) =>
            p.penalty_code.toLowerCase().includes(q) ||
            p.user_code.toLowerCase().includes(q) ||
            p.nickname.toLowerCase().includes(q) ||
            p.reason.toLowerCase().includes(q)
        );
      }
      return Promise.resolve(list);
    }

    const liftMatch = pathname.match(/^\/api\/admin\/penalties\/([^/]+)\/lift$/);
    if (liftMatch && method === 'POST') {
      const pCode = decodeURIComponent(liftMatch[1]);
      const pen = demoDb.penalties.find((p) => p.penalty_code === pCode);
      if (!pen) return Promise.reject(new Error('ペナルティが見つかりません'));
      pen.status = 2;
      pen.status_label = '解除済';
      const u = demoDb.users.find((x) => x.user_code === pen.user_code);
      if (u && pen.penalty_type === 1) {
        u.trust_score = Math.min(100, u.trust_score + 50);
        u.report_count = Math.max(0, u.report_count - 1);
      }
      if (u && pen.penalty_type === 4) {
        u.is_banned = false;
        u.trust_level = 'good';
      }
      return Promise.resolve({
        message: `ペナルティ ${pCode} を解除しました（デモ）`,
        target_id: pCode,
        trust_score_after: u ? u.trust_score : 100,
      });
    }

    if (pathname === '/api/admin/letters') {
      let list = demoDb.letters.slice();
      const q = (params.get('q') || '').trim().toLowerCase();
      const st = params.get('status');
      if (st) list = list.filter((l) => String(l.status) === st);
      if (q) {
        list = list.filter(
          (l) =>
            l.title.toLowerCase().includes(q) ||
            l.content.toLowerCase().includes(q) ||
            l.seller_code.toLowerCase().includes(q) ||
            l.seller_nickname.toLowerCase().includes(q)
        );
      }
      return Promise.resolve(list);
    }

    const stopMatch = pathname.match(/^\/api\/admin\/letters\/(\d+)\/stop$/);
    if (stopMatch && method === 'POST') {
      const id = Number(stopMatch[1]);
      const lt = demoDb.letters.find((l) => l.letter_id === id);
      if (!lt) return Promise.reject(new Error('出品が見つかりません'));
      lt.status = 4;
      lt.status_label = '停止・取り下げ';
      return Promise.resolve({ message: `出品 ID:${id} を強制停止しました（デモ）`, target_id: String(id) });
    }

    if (pathname === '/api/admin/system' || pathname === '/api/admin/system/ai') {
      if (method === 'PATCH' && opts.body) {
        demoDb.ai_analysis_enabled = Boolean(opts.body.ai_analysis_enabled);
      }
      return Promise.resolve({
        ai_analysis_enabled: demoDb.ai_analysis_enabled,
        gemini_configured: true,
        gemini_model: 'gemini-4-hydrogen',
        ai_global_daily_used: 42,
        ai_global_daily_limit: 1000,
        ai_free_daily_limit: 3,
        ai_sub_daily_limit: 30,
        ai_sub_extra_point_cost: 10,
        ai_rate_limit_max_requests: 5,
        ai_rate_limit_window_seconds: 60,
        trust_score_initial: 100,
        trust_score_ai_restrict_threshold: 70,
        trust_score_feature_restrict_threshold: 40,
        trust_score_ban_threshold: 0,
        admin_user_codes: ['M000001'],
      });
    }

    return Promise.reject(new Error(`未対応のデモエンドポイント: ${path}`));
  }

  // ---------- 認証ゲート ----------
  function showAuthGate(errorText) {
    el.authGate.hidden = false;
    el.appShell.hidden = true;
    el.authApiBase.value = state.apiBase;
    el.authAdminKey.value = state.adminKey;
    if (errorText) {
      el.authError.textContent = errorText;
      el.authError.hidden = false;
    } else {
      el.authError.hidden = true;
    }
  }

  function enterConsole() {
    el.authGate.hidden = true;
    el.appShell.hidden = false;
    if (state.demoMode) {
      el.connectionPill.textContent = 'Demo Mode';
      el.connectionPill.className = 'status-pill status-pill-demo';
    } else {
      el.connectionPill.textContent = 'Live API';
      el.connectionPill.className = 'status-pill status-pill-ok';
    }
    refreshAll(true);
  }

  el.authForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const apiBase = el.authApiBase.value.trim().replace(/\/+$/, '');
    const key = el.authAdminKey.value.trim();
    if (!apiBase || !key) {
      el.authError.textContent = 'API ベースURLと Admin API Key の両方を入力してください。';
      el.authError.hidden = false;
      return;
    }

    state.apiBase = apiBase;
    state.adminKey = key;
    state.demoMode = false;
    el.authSubmitBtn.disabled = true;
    el.authSubmitBtn.textContent = '接続検証中...';
    el.authError.hidden = true;

    try {
      await apiRequest('/api/admin/summary');
      sessionStorage.setItem(STORAGE_API_BASE, apiBase);
      sessionStorage.setItem(STORAGE_API_KEY, key);
      sessionStorage.removeItem(STORAGE_DEMO_MODE);
      enterConsole();
    } catch (err) {
      el.authError.textContent = err.message || '接続に失敗しました。';
      el.authError.hidden = false;
    } finally {
      el.authSubmitBtn.disabled = false;
      el.authSubmitBtn.textContent = 'コンソールに接続';
    }
  });

  el.authDemoBtn.addEventListener('click', () => {
    state.demoMode = true;
    initDemoDb();
    sessionStorage.setItem(STORAGE_DEMO_MODE, '1');
    enterConsole();
    showToast('デモモードで起動しました（実DBには影響しません）');
  });

  el.logoutBtn.addEventListener('click', () => {
    sessionStorage.removeItem(STORAGE_API_KEY);
    sessionStorage.removeItem(STORAGE_DEMO_MODE);
    state.adminKey = '';
    state.demoMode = false;
    closeDrawer();
    showAuthGate('');
  });

  // ---------- ビュー切替・サイドバー ----------
  function switchView(viewName) {
    if (!VIEW_TITLES[viewName]) return;
    state.currentView = viewName;
    el.viewTitle.textContent = VIEW_TITLES[viewName];

    el.navItems.forEach((btn) => {
      btn.classList.toggle('is-active', btn.dataset.view === viewName);
    });
    el.views.forEach((sec) => {
      sec.classList.toggle('is-active', sec.id === `view-${viewName}`);
    });

    loadActiveView();
  }

  el.navItems.forEach((btn) => {
    btn.addEventListener('click', () => switchView(btn.dataset.view));
  });

  el.toggleSidebarBtn.addEventListener('click', () => {
    el.sidebar.classList.toggle('is-collapsed');
  });

  // ---------- データ読込 ----------
  async function loadSummary() {
    const data = await apiRequest('/api/admin/summary');
    state.summary = data;
    renderSummary();
  }

  async function loadBanQueue() {
    const list = await apiRequest('/api/admin/ban-candidates');
    state.banCandidates = list;
    renderBanQueueList();

    if (list.length === 0) {
      state.selectedCandidateCode = null;
      state.selectedCandidateDetail = null;
      el.triageEmptyState.hidden = false;
      el.triageDetailContent.hidden = true;
      return;
    }

    const stillExists = list.some((c) => c.user_code === state.selectedCandidateCode);
    const nextCode = stillExists ? state.selectedCandidateCode : list[0].user_code;
    await selectBanCandidate(nextCode);
  }

  async function selectBanCandidate(userCode) {
    state.selectedCandidateCode = userCode;
    renderBanQueueList();
    try {
      const detail = await apiRequest(`/api/admin/users/${encodeURIComponent(userCode)}`);
      state.selectedCandidateDetail = detail;
      renderBanCandidateDetail(detail);
    } catch (err) {
      showToast(err.message || '候補詳細の取得に失敗しました', 'error');
    }
  }

  let usersRequestSeq = 0;

  async function loadUsers() {
    // 連続入力時に古いレスポンスが後から届いて上書きしないよう、最新リクエストのみ描画する
    const seq = ++usersRequestSeq;
    const params = new URLSearchParams();
    const q = el.userSearchInput.value.trim();
    if (q) params.set('q', q);
    params.set('status', el.userStatusFilter.value);
    params.set('subscription', el.userSubFilter.value);
    params.set('sort', el.userSortSelect.value);

    const list = await apiRequest(`/api/admin/users?${params.toString()}`);
    if (seq !== usersRequestSeq) return;
    state.users = list;
    renderUsersTable();
  }

  async function loadPenalties() {
    const params = new URLSearchParams();
    const q = el.penaltySearchInput.value.trim();
    if (q) params.set('q', q);
    if (el.penaltyTypeFilter.value) params.set('penalty_type', el.penaltyTypeFilter.value);
    if (el.penaltyStatusFilter.value) params.set('status', el.penaltyStatusFilter.value);

    const list = await apiRequest(`/api/admin/penalties?${params.toString()}`);
    state.penalties = list;
    renderPenaltiesTable();
  }

  async function loadLetters() {
    const params = new URLSearchParams();
    const q = el.letterSearchInput.value.trim();
    if (q) params.set('q', q);
    if (el.letterStatusFilter.value) params.set('status', el.letterStatusFilter.value);

    const list = await apiRequest(`/api/admin/letters?${params.toString()}`);
    state.letters = list;
    renderLettersTable();
  }

  async function loadSystem() {
    const data = await apiRequest('/api/admin/system');
    state.system = data;
    renderSystemView();
  }

  async function loadActiveView() {
    try {
      if (state.currentView === 'overview') await loadSummary();
      else if (state.currentView === 'ban-queue') await loadBanQueue();
      else if (state.currentView === 'users') await loadUsers();
      else if (state.currentView === 'penalties') await loadPenalties();
      else if (state.currentView === 'letters') await loadLetters();
      else if (state.currentView === 'system') await loadSystem();
      el.lastUpdated.textContent = `最終更新: ${formatDateTime(new Date().toISOString())}`;
    } catch (err) {
      if (err && err.status === 403) {
        showAuthGate('Admin API Key が無効です。再度入力してください。');
        return;
      }
      showToast(err.message || 'データ取得に失敗しました', 'error');
    }
  }

  async function refreshAll(silent) {
    try {
      await loadSummary();
      if (state.currentView !== 'overview') {
        await loadActiveView();
      }
      if (state.drawerUserCode) {
        await openUserDrawer(state.drawerUserCode, true);
      }
      el.lastUpdated.textContent = `最終更新: ${formatDateTime(new Date().toISOString())}`;
      if (!silent) showToast('最新データに更新しました');
    } catch (err) {
      if (err && err.status === 403) {
        showAuthGate('Admin API Key が無効です。再度入力してください。');
        return;
      }
      showToast(err.message || '更新に失敗しました', 'error');
    }
  }

  // ---------- レンダリング：概要 ----------
  function renderSummary() {
    const s = state.summary;
    if (!s) return;

    el.kpiBanQueue.textContent = String(s.ban_review_pending_count);
    el.kpiRestricted.textContent = String(s.restricted_users_count);
    el.kpiBanned.textContent = String(s.banned_users_count);
    el.kpiUsers.textContent = `${s.active_users} / ${s.total_users}`;
    el.kpiSubsSub.textContent = `サブスク加入: ${s.active_subscriptions_count}名（退会 ${s.deleted_users}名）`;
    el.kpiLetters.textContent = String(s.active_letters_count);
    el.kpiAiStatus.textContent = s.ai_analysis_enabled ? '稼働中' : '停止中';
    el.kpiAiStatus.style.color = s.ai_analysis_enabled ? 'var(--ok)' : 'var(--danger)';
    el.kpiAiUsageSub.textContent = `本日 ${s.ai_global_daily_used} / ${s.ai_global_daily_limit} 回`;

    // サイドバーバッジ更新
    el.navBadgeBanQueue.textContent = String(s.ban_review_pending_count);
    el.navBadgeBanQueue.hidden = s.ban_review_pending_count === 0;
    el.navBadgeUsers.textContent = String(s.total_users);
    el.navBadgeLetters.textContent = String(s.active_letters_count);

    if (!s.recent_penalties || s.recent_penalties.length === 0) {
      el.overviewRecentBody.innerHTML =
        '<tr><td colspan="6" class="empty-state">直近の通報・ペナルティ履歴はありません</td></tr>';
      return;
    }

    el.overviewRecentBody.innerHTML = s.recent_penalties
      .map(
        (p) => `
      <tr>
        <td>${esc(formatDateTime(p.created_at))}</td>
        <td>
          <button type="button" class="link-btn" data-open-user="${esc(p.user_code)}">
            ${esc(p.nickname)} <code>${esc(p.user_code)}</code>
          </button>
        </td>
        <td>${penaltyTypeBadgeHtml(p.penalty_type, p.penalty_type_label)}</td>
        <td><span class="badge ${p.status === 1 ? 'badge-danger' : 'badge-muted'}">${esc(p.status_label)}</span></td>
        <td class="reason-cell" title="${esc(p.reason)}">${esc(p.reason)}</td>
        <td>
          <button type="button" class="btn btn-secondary btn-sm" data-open-user="${esc(p.user_code)}">詳細</button>
        </td>
      </tr>`
      )
      .join('');
  }

  // ---------- レンダリング：BAN審査2ペイン（案B） ----------
  function renderBanQueueList() {
    const list = state.banCandidates;
    el.triageCountLabel.textContent = `${list.length}件`;
    if (list.length === 0) {
      el.triageList.innerHTML = '<div class="empty-state">審査待ちはありません</div>';
      return;
    }

    el.triageList.innerHTML = list
      .map((item) => {
        const isSel = item.user_code === state.selectedCandidateCode;
        return `
        <button type="button" class="triage-item ${isSel ? 'is-selected' : ''}" data-candidate-code="${esc(item.user_code)}">
          <div class="triage-item-top">
            <strong>${esc(item.nickname)} <code>${esc(item.user_code)}</code></strong>
            <span class="badge badge-danger-pulse">品性 ${item.trust_score}</span>
          </div>
          <div class="muted-meta">通報 ${item.report_count}件 / 審査要請 ${esc(formatDateTime(item.review_requested_at))}</div>
          <p class="triage-item-reason">${esc(item.latest_report_reason || '（通報理由の詳細を確認してください）')}</p>
        </button>`;
      })
      .join('');
  }

  function renderBanCandidateDetail(detail) {
    el.triageEmptyState.hidden = true;
    el.triageDetailContent.hidden = false;

    el.triageNickname.textContent = detail.nickname;
    el.triageUserCode.textContent = detail.user_code;
    el.triageMeta.textContent = `${detail.email} / 登録日 ${formatDateOnly(detail.created_at)}`;
    el.triageTrustScore.textContent = String(detail.trust_score);
    el.triageReportCount.textContent = `${detail.report_count}件`;
    el.triageLetterCount.textContent = `${detail.active_letter_count}件`;
    el.triagePoint.textContent = `${detail.user_point.toLocaleString('ja-JP')}pt`;
    el.triageTradeStat.textContent =
      detail.average_rating != null
        ? `${detail.matching_count}件 / ★${detail.average_rating}`
        : `${detail.matching_count}件 / 評価なし`;

    el.triagePenaltyList.innerHTML = buildPenaltyTimelineHtml(detail.penalty_history);
    el.triageLetterList.innerHTML = buildUserLettersHtml(detail.letters);
    el.triageReasonInput.value = '';
  }

  // ---------- レンダリング：ユーザー一覧（案A） ----------
  function renderUsersTable() {
    el.usersCountLabel.textContent = `${state.users.length}名`;
    if (state.users.length === 0) {
      el.usersTableBody.innerHTML =
        '<tr><td colspan="10" class="empty-state">条件に一致するユーザーが見つかりませんでした</td></tr>';
      return;
    }

    el.usersTableBody.innerHTML = state.users
      .map((u) => {
        const fill = trustFillClass(u.trust_score, u.trust_level);
        return `
        <tr data-open-user="${esc(u.user_code)}">
          <td><code>${esc(u.user_code)}</code></td>
          <td class="user-cell">
            <strong>${esc(u.nickname)}</strong>
            <small>${esc(u.email)}</small>
          </td>
          <td>${trustBadgeHtml(u.trust_level)}</td>
          <td>
            <div class="trust-inline">
              <strong>${u.trust_score}</strong>
              <div class="trust-bar-sm">
                <div class="trust-bar-fill ${fill}" style="width:${u.trust_score}%"></div>
              </div>
            </div>
          </td>
          <td>${u.report_count > 0 ? `<strong style="color:var(--danger)">${u.report_count}</strong>` : '0'}</td>
          <td>${u.user_point.toLocaleString('ja-JP')}pt</td>
          <td>${u.has_active_subscription ? '<span class="badge badge-premium">プレミアム</span>' : '<span class="badge badge-muted">無料</span>'}</td>
          <td>${u.active_letter_count}件</td>
          <td>${esc(formatDateOnly(u.created_at))}</td>
          <td>
            <button type="button" class="btn btn-secondary btn-sm" data-open-user="${esc(u.user_code)}">詳細</button>
          </td>
        </tr>`;
      })
      .join('');
  }

  // ---------- レンダリング：通報・ペナルティログ ----------
  function renderPenaltiesTable() {
    el.penaltiesCountLabel.textContent = `${state.penalties.length}件`;
    if (state.penalties.length === 0) {
      el.penaltiesTableBody.innerHTML =
        '<tr><td colspan="8" class="empty-state">該当するペナルティ履歴がありません</td></tr>';
      return;
    }

    el.penaltiesTableBody.innerHTML = state.penalties
      .map(
        (p) => `
      <tr>
        <td>${esc(formatDateTime(p.created_at))}</td>
        <td><code>${esc(p.penalty_code)}</code></td>
        <td>
          <button type="button" class="link-btn" data-open-user="${esc(p.user_code)}">
            ${esc(p.nickname)} <code>${esc(p.user_code)}</code>
          </button>
        </td>
        <td>${penaltyTypeBadgeHtml(p.penalty_type, p.penalty_type_label)}</td>
        <td><span class="badge ${p.status === 1 ? 'badge-danger' : 'badge-muted'}">${esc(p.status_label)}</span></td>
        <td class="reason-cell" title="${esc(p.reason)}">${esc(p.reason)}</td>
        <td>${p.end_at ? esc(formatDateTime(p.end_at)) : '無期限'}</td>
        <td>
          ${
            p.status === 1
              ? `<button type="button" class="btn btn-secondary btn-sm" data-lift-penalty="${esc(p.penalty_code)}">解除</button>`
              : '<span class="muted-meta">-</span>'
          }
        </td>
      </tr>`
      )
      .join('');
  }

  // ---------- レンダリング：出品監視 ----------
  function renderLettersTable() {
    el.lettersCountLabel.textContent = `${state.letters.length}件`;
    if (state.letters.length === 0) {
      el.lettersTableBody.innerHTML =
        '<tr><td colspan="8" class="empty-state">該当する出品がありません</td></tr>';
      return;
    }

    el.lettersTableBody.innerHTML = state.letters
      .map(
        (lt) => `
      <tr>
        <td><code>#${lt.letter_id}</code></td>
        <td>
          <button type="button" class="link-btn" data-open-user="${esc(lt.seller_code)}">
            ${esc(lt.seller_nickname)} <code>${esc(lt.seller_code)}</code>
          </button>
        </td>
        <td><span class="badge badge-muted">${esc(lt.category_name)}</span></td>
        <td class="user-cell">
          <strong>${esc(lt.title)}</strong>
          <small class="reason-cell" title="${esc(lt.content)}">${esc(lt.content)}</small>
        </td>
        <td>${lt.point}pt / ${lt.desired_duration}分</td>
        <td>${letterStatusBadgeHtml(lt.status, lt.status_label)}</td>
        <td>${esc(formatDateTime(lt.created_at))}</td>
        <td>
          ${
            lt.status !== 4
              ? `<button type="button" class="btn btn-danger-outline btn-sm" data-stop-letter="${lt.letter_id}" data-letter-title="${esc(lt.title)}">強制停止</button>`
              : '<span class="muted-meta">停止済</span>'
          }
        </td>
      </tr>`
      )
      .join('');
  }

  // ---------- レンダリング：システム管理 ----------
  function renderSystemView() {
    const s = state.system;
    if (!s) return;

    el.sysAiBadge.textContent = s.ai_analysis_enabled ? '稼働中' : '緊急停止中';
    el.sysAiBadge.className = `badge ${s.ai_analysis_enabled ? 'badge-ok' : 'badge-danger-pulse'}`;

    const pct = s.ai_global_daily_limit > 0
      ? Math.min(100, Math.round((s.ai_global_daily_used / s.ai_global_daily_limit) * 100))
      : 0;
    el.sysAiUsageText.textContent = `${s.ai_global_daily_used} / ${s.ai_global_daily_limit} 回（${pct}%）`;
    el.sysAiUsageBar.style.width = `${pct}%`;

    el.sysGeminiModel.textContent = s.gemini_model;
    el.sysGeminiKeyBadge.textContent = s.gemini_configured ? 'GEMINI_API_KEY 設定済' : 'GEMINI_API_KEY 未設定';
    el.sysGeminiKeyBadge.className = `badge ${s.gemini_configured ? 'badge-ok' : 'badge-danger'}`;

    if (s.ai_analysis_enabled) {
      el.sysToggleAiBtn.textContent = 'AI分析を緊急停止する';
      el.sysToggleAiBtn.className = 'btn btn-danger';
    } else {
      el.sysToggleAiBtn.textContent = 'AI分析を再開する';
      el.sysToggleAiBtn.className = 'btn btn-ok';
    }

    el.sysQuotaList.innerHTML = [
      ['無料会員の日次上限', `${s.ai_free_daily_limit} 回 / 日`],
      ['プレミアム会員の日次上限', `${s.ai_sub_daily_limit} 回 / 日`],
      ['プレミアム超過時の追加コスト', `${s.ai_sub_extra_point_cost} pt / 回`],
      ['短時間連打制限', `${s.ai_rate_limit_max_requests} 回 / ${s.ai_rate_limit_window_seconds} 秒`],
      ['サーバー全体の日次上限', `${s.ai_global_daily_limit} 回 / 日`],
    ]
      .map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`)
      .join('');

    el.sysThresholdList.innerHTML = [
      ['初期品性値', `${s.trust_score_initial}`],
      ['AI利用制限（7日間）発動', `${s.trust_score_ai_restrict_threshold} 以下`],
      ['主要機能制限（14日間）発動', `${s.trust_score_feature_restrict_threshold} 以下`],
      ['運営BAN審査通知 発動', `${s.trust_score_ban_threshold} 以下`],
      [
        'BAN審査通知先の運営コード',
        s.admin_user_codes && s.admin_user_codes.length > 0 ? s.admin_user_codes.join(', ') : '未設定',
      ],
    ]
      .map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`)
      .join('');
  }

  // ---------- 共通コンポーネント：タイムライン & ユーザー出品 ----------
  function buildPenaltyTimelineHtml(penalties) {
    if (!penalties || penalties.length === 0) {
      return '<div class="muted-meta">ペナルティ・通報履歴はありません。</div>';
    }
    return penalties
      .map(
        (p) => `
      <div class="timeline-item ${p.status !== 1 ? 'is-inactive' : ''}">
        <div class="timeline-top">
          <div class="timeline-meta">
            ${penaltyTypeBadgeHtml(p.penalty_type, p.penalty_type_label)}
            <code>${esc(p.penalty_code)}</code>
            <span class="badge ${p.status === 1 ? 'badge-danger' : 'badge-muted'}">${esc(p.status_label)}</span>
          </div>
          <div class="timeline-meta">
            <span class="muted-meta">${esc(formatDateTime(p.created_at))}</span>
            ${
              p.status === 1
                ? `<button type="button" class="btn btn-secondary btn-sm" data-lift-penalty="${esc(p.penalty_code)}">解除</button>`
                : ''
            }
          </div>
        </div>
        <p class="timeline-reason">${esc(p.reason)}</p>
      </div>`
      )
      .join('');
  }

  function buildUserLettersHtml(letters) {
    if (!letters || letters.length === 0) {
      return '<div class="muted-meta">出品履歴はありません。</div>';
    }
    return letters
      .map(
        (lt) => `
      <div class="compact-item">
        <div class="compact-item-main">
          <strong>#${lt.letter_id} ${esc(lt.title)}</strong>
          <small>${esc(lt.category_name)} / ${lt.point}pt / ${lt.desired_duration}分 / ${esc(formatDateTime(lt.created_at))}</small>
        </div>
        <div class="timeline-meta">
          ${letterStatusBadgeHtml(lt.status, lt.status_label)}
          ${
            lt.status !== 4
              ? `<button type="button" class="btn btn-danger-outline btn-sm" data-stop-letter="${lt.letter_id}" data-letter-title="${esc(lt.title)}">停止</button>`
              : ''
          }
        </div>
      </div>`
      )
      .join('');
  }

  // ---------- 右スライド詳細ドロワー（案A） ----------
  async function openUserDrawer(userCode, keepOpen) {
    if (state.drawerUserCode !== userCode) {
      // 読み込み中に前ユーザーの処置ボタンを押せないよう消しておく
      el.drawerActionButtons.innerHTML = '';
    }
    state.drawerUserCode = userCode;
    if (!keepOpen) {
      el.drawerBackdrop.hidden = false;
      el.userDrawer.classList.add('is-open');
      el.userDrawer.setAttribute('aria-hidden', 'false');
    }

    try {
      const detail = await apiRequest(`/api/admin/users/${encodeURIComponent(userCode)}`);
      // 取得中に別ユーザーへ切り替わった／閉じられた場合は古い詳細を描画しない
      if (state.drawerUserCode !== userCode) return;
      state.drawerUserDetail = detail;
      renderUserDrawer(detail);
    } catch (err) {
      if (state.drawerUserCode !== userCode) return;
      showToast(err.message || 'ユーザー詳細の取得に失敗しました', 'error');
      closeDrawer();
    }
  }

  function renderUserDrawer(u) {
    const meta = TRUST_LEVEL_META[u.trust_level] || TRUST_LEVEL_META.good;
    el.drawerNickname.textContent = u.nickname;
    el.drawerUserCode.textContent = u.user_code;
    el.drawerStatusBadge.textContent = meta.label;
    el.drawerStatusBadge.className = `badge ${meta.badgeClass}`;
    el.drawerEmail.textContent = `${u.email} / 登録日 ${formatDateOnly(u.created_at)}`;

    el.drawerTrustScore.textContent = `${u.trust_score} / 100`;
    el.drawerTrustBar.style.width = `${u.trust_score}%`;
    el.drawerTrustBar.className = `progress-fill ${trustFillClass(u.trust_score, u.trust_level)}`;

    el.drawerPoint.textContent = `${u.user_point.toLocaleString('ja-JP')}pt`;
    el.drawerRankPlan.textContent = `${u.rank_name || '未設定'} / ${u.has_active_subscription ? 'プレミアム' : '無料'}`;
    el.drawerMatchingCount.textContent = `${u.matching_count}件`;
    el.drawerRating.textContent =
      u.average_rating != null ? `★${u.average_rating} (${u.review_count}件)` : '評価なし';
    el.drawerIntro.textContent = u.introduction || '（未設定）';

    const actionHtml = [];
    if (!u.is_deleted) {
      if (u.is_banned) {
        actionHtml.push(
          `<button type="button" class="btn btn-ok" data-drawer-action="unban">BANを解除する</button>`
        );
      } else {
        actionHtml.push(
          `<button type="button" class="btn btn-danger" data-drawer-action="ban">手動BANを実行する</button>`
        );
      }
      if (u.has_ban_review_pending) {
        actionHtml.push(
          `<button type="button" class="btn btn-secondary" data-drawer-action="dismiss-review">BAN審査を見送る</button>`
        );
      }
    }
    el.drawerActionButtons.innerHTML = actionHtml.join('');

    el.drawerPenaltyList.innerHTML = buildPenaltyTimelineHtml(u.penalty_history);
    el.drawerLetterList.innerHTML = buildUserLettersHtml(u.letters);
  }

  function closeDrawer() {
    state.drawerUserCode = null;
    state.drawerUserDetail = null;
    el.drawerBackdrop.hidden = true;
    el.userDrawer.classList.remove('is-open');
    el.userDrawer.setAttribute('aria-hidden', 'true');
  }

  el.closeDrawerBtn.addEventListener('click', closeDrawer);
  el.drawerBackdrop.addEventListener('click', closeDrawer);

  // ---------- 2段階確認モーダル ----------
  function openActionModal(config) {
    el.actionModalTitle.textContent = config.title;
    el.actionModalDesc.textContent = config.desc;
    el.actionModalConfirm.textContent = config.confirmText || '実行する';
    el.actionModalConfirm.className = `btn ${config.confirmClass || 'btn-danger'}`;
    el.actionModalError.hidden = true;

    state.modalRequireInput = Boolean(config.requireInput);
    state.modalRequireCode = config.requireCode || '';
    state.modalHandler = config.onConfirm;

    if (config.showInput) {
      el.actionModalInputWrap.hidden = false;
      el.actionModalInputLabel.textContent = config.inputLabel || '理由';
      el.actionModalInput.value = config.defaultInput || '';
      el.actionModalInput.placeholder = config.inputPlaceholder || '';
    } else {
      el.actionModalInputWrap.hidden = true;
      el.actionModalInput.value = '';
    }

    if (config.requireCode) {
      el.actionModalCodeWrap.hidden = false;
      el.actionModalCodeLabel.textContent = `誤操作防止のため対象コード「${config.requireCode}」を入力してください`;
      el.actionModalCodeInput.value = '';
      el.actionModalCodeInput.placeholder = config.requireCode;
    } else {
      el.actionModalCodeWrap.hidden = true;
      el.actionModalCodeInput.value = '';
    }

    el.actionModal.showModal();
  }

  function closeActionModal() {
    if (el.actionModal.open) el.actionModal.close();
    state.modalHandler = null;
  }

  el.actionModalClose.addEventListener('click', closeActionModal);
  el.actionModalCancel.addEventListener('click', closeActionModal);
  el.actionModalForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const inputVal = el.actionModalInput.value.trim();
    const codeVal = el.actionModalCodeInput.value.trim();

    if (state.modalRequireInput && inputVal.length < 3) {
      el.actionModalError.textContent = '理由は3文字以上で入力してください。';
      el.actionModalError.hidden = false;
      return;
    }
    if (state.modalRequireCode && codeVal !== state.modalRequireCode) {
      el.actionModalError.textContent = `確認コードが一致しません（${state.modalRequireCode} を入力してください）。`;
      el.actionModalError.hidden = false;
      return;
    }

    el.actionModalError.hidden = true;
    el.actionModalConfirm.disabled = true;
    try {
      if (state.modalHandler) {
        await state.modalHandler(inputVal);
      }
      closeActionModal();
    } catch (err) {
      el.actionModalError.textContent = err.message || '操作に失敗しました。';
      el.actionModalError.hidden = false;
    } finally {
      el.actionModalConfirm.disabled = false;
    }
  });

  // ---------- 運営アクションハンドラ ----------
  function promptBanUser(userCode, nickname, prefilledReason) {
    openActionModal({
      title: `手動BAN実行：${nickname} (${userCode})`,
      desc: 'このアカウントを永久利用停止（BAN）にします。出品中レターの停止・進行中取引のキャンセル・サブスク解約が同時に実行されます。',
      showInput: true,
      requireInput: true,
      inputLabel: 'BAN理由（ユーザーへ通知されます・3文字以上）',
      defaultInput: prefilledReason || '',
      inputPlaceholder: '例: 複数回の重大なハラスメント通報を確認したため永久利用停止',
      requireCode: userCode,
      confirmText: '手動BANを確定する',
      confirmClass: 'btn-danger',
      onConfirm: async (reason) => {
        const res = await apiRequest(`/api/admin/users/${encodeURIComponent(userCode)}/ban`, {
          method: 'POST',
          body: { reason },
        });
        showToast(res.message || '手動BANを実行しました', 'ok');
        await refreshAll(true);
      },
    });
  }

  function promptUnbanUser(userCode, nickname) {
    openActionModal({
      title: `BAN解除：${nickname} (${userCode})`,
      desc: 'このユーザーのアカウント利用停止（BAN）を解除し、再度ログイン可能な状態へ戻します。',
      confirmText: 'BANを解除する',
      confirmClass: 'btn-ok',
      onConfirm: async () => {
        const res = await apiRequest(`/api/admin/users/${encodeURIComponent(userCode)}/unban`, {
          method: 'POST',
        });
        showToast(res.message || 'BANを解除しました', 'ok');
        await refreshAll(true);
      },
    });
  }

  function promptDismissReview(userCode, nickname, prefilledNote) {
    openActionModal({
      title: `BAN審査の見送り：${nickname} (${userCode})`,
      desc: 'BAN審査待ちステータスを完了（見送り）にし、審査キューから外します。',
      showInput: true,
      requireInput: false,
      inputLabel: '運営メモ（任意）',
      defaultInput: prefilledNote || '',
      inputPlaceholder: '例: 会話履歴を確認した結果、誤通報と判断',
      confirmText: '審査を見送る',
      confirmClass: 'btn-primary',
      onConfirm: async (note) => {
        const res = await apiRequest(
          `/api/admin/users/${encodeURIComponent(userCode)}/dismiss-ban-review`,
          {
            method: 'POST',
            body: { note: note || null },
          }
        );
        showToast(res.message || 'BAN審査を見送りました', 'ok');
        await refreshAll(true);
      },
    });
  }

  function promptLiftPenalty(penaltyCode) {
    openActionModal({
      title: `ペナルティ解除：${penaltyCode}`,
      desc: 'このペナルティを解除済みにし、品性値および利用制限状態を即時再計算します。',
      confirmText: '解除する',
      confirmClass: 'btn-primary',
      onConfirm: async () => {
        const res = await apiRequest(
          `/api/admin/penalties/${encodeURIComponent(penaltyCode)}/lift`,
          { method: 'POST' }
        );
        showToast(res.message || 'ペナルティを解除しました', 'ok');
        await refreshAll(true);
      },
    });
  }

  function promptStopLetter(letterId, title) {
    openActionModal({
      title: `出品の強制停止：#${letterId}`,
      desc: `出品「${title}」を強制的に停止（非公開）にし、出品者へ理由を通知します。`,
      showInput: true,
      requireInput: true,
      inputLabel: '停止理由（3文字以上）',
      defaultInput: '利用規約・安全基準に基づき運営が掲載を停止しました。',
      confirmText: '強制停止を実行',
      confirmClass: 'btn-danger',
      onConfirm: async (reason) => {
        const res = await apiRequest(`/api/admin/letters/${letterId}/stop`, {
          method: 'POST',
          body: { reason },
        });
        showToast(res.message || '出品を強制停止しました', 'ok');
        await refreshAll(true);
      },
    });
  }

  // ---------- イベント登録 ----------
  el.refreshBtn.addEventListener('click', () => refreshAll(false));

  el.kpiCardBanQueue.addEventListener('click', () => switchView('ban-queue'));
  el.kpiCardLetters.addEventListener('click', () => switchView('letters'));
  el.kpiCardAi.addEventListener('click', () => switchView('system'));
  el.overviewSeeAllPenalties.addEventListener('click', () => switchView('penalties'));

  document.querySelectorAll('[data-jump-users]').forEach((card) => {
    card.addEventListener('click', () => {
      el.userStatusFilter.value = card.dataset.jumpUsers;
      switchView('users');
    });
  });

  // BAN審査キュー：候補選択・処置
  el.triageList.addEventListener('click', (event) => {
    const item = event.target.closest('[data-candidate-code]');
    if (!item) return;
    selectBanCandidate(item.dataset.candidateCode);
  });

  el.triageBanBtn.addEventListener('click', () => {
    const d = state.selectedCandidateDetail;
    if (!d) return;
    promptBanUser(d.user_code, d.nickname, el.triageReasonInput.value.trim());
  });

  el.triageDismissBtn.addEventListener('click', () => {
    const d = state.selectedCandidateDetail;
    if (!d) return;
    promptDismissReview(d.user_code, d.nickname, el.triageReasonInput.value.trim());
  });

  // ユーザー詳細ドロワー内の処置ボタン
  el.drawerActionButtons.addEventListener('click', (event) => {
    const btn = event.target.closest('[data-drawer-action]');
    const d = state.drawerUserDetail;
    if (!btn || !d) return;
    const action = btn.dataset.drawerAction;
    if (action === 'ban') promptBanUser(d.user_code, d.nickname, '');
    else if (action === 'unban') promptUnbanUser(d.user_code, d.nickname);
    else if (action === 'dismiss-review') promptDismissReview(d.user_code, d.nickname, '');
  });

  // 全体クリック委譲（ユーザー詳細を開く・ペナルティ解除・出品停止）
  document.addEventListener('click', (event) => {
    const liftBtn = event.target.closest('[data-lift-penalty]');
    if (liftBtn) {
      event.stopPropagation();
      promptLiftPenalty(liftBtn.dataset.liftPenalty);
      return;
    }
    const stopBtn = event.target.closest('[data-stop-letter]');
    if (stopBtn) {
      event.stopPropagation();
      promptStopLetter(Number(stopBtn.dataset.stopLetter), stopBtn.dataset.letterTitle || '');
      return;
    }
    const openUserTarget = event.target.closest('[data-open-user]');
    if (openUserTarget) {
      openUserDrawer(openUserTarget.dataset.openUser, false);
    }
  });

  // 検索・フィルタ（デバウンス）
  let debounceId = null;
  function debounceLoad(fn) {
    if (debounceId) window.clearTimeout(debounceId);
    debounceId = window.setTimeout(() => fn(), 220);
  }

  el.globalSearchInput.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') {
      el.userSearchInput.value = el.globalSearchInput.value.trim();
      el.userStatusFilter.value = 'all';
      switchView('users');
    }
  });

  el.userSearchInput.addEventListener('input', () => debounceLoad(loadUsers));
  el.userStatusFilter.addEventListener('change', loadUsers);
  el.userSubFilter.addEventListener('change', loadUsers);
  el.userSortSelect.addEventListener('change', loadUsers);

  el.penaltySearchInput.addEventListener('input', () => debounceLoad(loadPenalties));
  el.penaltyTypeFilter.addEventListener('change', loadPenalties);
  el.penaltyStatusFilter.addEventListener('change', loadPenalties);

  el.letterSearchInput.addEventListener('input', () => debounceLoad(loadLetters));
  el.letterStatusFilter.addEventListener('change', loadLetters);

  // CSV出力（Excel文字化け防止のため UTF-8 BOM 付き）
  el.exportUsersCsvBtn.addEventListener('click', () => {
    if (!state.users || state.users.length === 0) {
      showToast('出力するユーザーデータがありません', 'error');
      return;
    }
    const headers = [
      '会員コード',
      'ニックネーム',
      'メールアドレス',
      '状態',
      '品性値',
      '通報件数',
      '所持ポイント',
      'サブスク',
      '出品中件数',
      '登録日時',
    ];
    // 数式インジェクション対策：= + - @ タブ CR で始まる値は先頭に ' を付けて文字列扱いにする
    const csvEscape = (v) => {
      let s = String(v == null ? '' : v);
      if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`;
      return `"${s.replace(/"/g, '""')}"`;
    };
    const rows = state.users.map((u) => [
      u.user_code,
      u.nickname,
      u.email,
      (TRUST_LEVEL_META[u.trust_level] || { label: u.trust_level }).label,
      u.trust_score,
      u.report_count,
      u.user_point,
      u.has_active_subscription ? 'プレミアム' : '無料',
      u.active_letter_count,
      formatDateTime(u.created_at),
    ]);
    const csv = '\uFEFF' + [headers, ...rows].map((r) => r.map(csvEscape).join(',')).join('\r\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `kokoro_users_${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
    showToast(`${state.users.length}件のユーザーをCSV出力しました`, 'ok');
  });

  // システム管理：AI緊急停止スイッチ切替
  el.sysToggleAiBtn.addEventListener('click', () => {
    if (!state.system) return;
    const nextEnabled = !state.system.ai_analysis_enabled;
    openActionModal({
      title: nextEnabled ? 'AI分析機能を再開しますか？' : 'AI分析機能を緊急停止しますか？',
      desc: nextEnabled
        ? '全ユーザー向けに AI分析エンドポイントの稼働を再開します。'
        : '全AI分析エンドポイントが即座に 503（メンテナンス停止）を返すようになります。',
      confirmText: nextEnabled ? '再開する' : '緊急停止する',
      confirmClass: nextEnabled ? 'btn-ok' : 'btn-danger',
      onConfirm: async () => {
        const updated = await apiRequest('/api/admin/system/ai', {
          method: 'PATCH',
          body: { ai_analysis_enabled: nextEnabled },
        });
        state.system = updated;
        renderSystemView();
        await loadSummary();
        showToast(nextEnabled ? 'AI分析を再開しました' : 'AI分析を緊急停止しました', 'ok');
      },
    });
  });

  // キーボードショートカット（/ 検索, R 更新, Esc 閉じる, ↑↓ BAN審査キュー移動）
  document.addEventListener('keydown', (event) => {
    if (el.appShell.hidden) return;
    const tag = document.activeElement ? document.activeElement.tagName : '';
    const isTyping = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';

    if (event.key === 'Escape') {
      if (el.actionModal.open) closeActionModal();
      else if (state.drawerUserCode) closeDrawer();
      return;
    }

    if (isTyping) return;

    if (event.key === '/') {
      event.preventDefault();
      if (state.currentView === 'users') el.userSearchInput.focus();
      else if (state.currentView === 'penalties') el.penaltySearchInput.focus();
      else if (state.currentView === 'letters') el.letterSearchInput.focus();
      else el.globalSearchInput.focus();
    } else if (event.key === 'r' || event.key === 'R') {
      event.preventDefault();
      refreshAll(false);
    } else if (
      state.currentView === 'ban-queue' &&
      (event.key === 'ArrowDown' || event.key === 'ArrowUp') &&
      state.banCandidates.length > 0
    ) {
      event.preventDefault();
      const idx = state.banCandidates.findIndex(
        (c) => c.user_code === state.selectedCandidateCode
      );
      const delta = event.key === 'ArrowDown' ? 1 : -1;
      const nextIdx =
        idx < 0
          ? 0
          : (idx + delta + state.banCandidates.length) % state.banCandidates.length;
      selectBanCandidate(state.banCandidates[nextIdx].user_code);
    }
  });

  // ---------- 初期起動 ----------
  if (state.demoMode) {
    initDemoDb();
    enterConsole();
  } else if (state.adminKey) {
    apiRequest('/api/admin/summary')
      .then(() => enterConsole())
      .catch(() => showAuthGate('セッションが切れたか、バックエンドに接続できませんでした。'));
  } else {
    showAuthGate('');
  }
})();
