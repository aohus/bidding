import { AuthService } from './auth';
import { buildExternalBidQuery } from './externalBidQuery';
import type { BidType } from './bidType';
import { BidSearchParams, BidApiResponse, LicenseCatalogEntry, BidAValueItem, BidItem, BidAttachmentsResponse, PrtcptPsblRgnItem, UserLocation, BookmarkWithStatus, BidResultResponse, BusinessProfile, PaginatedBookmarks, BookmarkSortField, BookmarkSortDir, BookmarkOpengStatus, EstimateRateResponse, EstimateRateDistributionResponse, StrategyBandResponse } from '@/types/bid';
import type { ApiKey, ApiKeyCreated, SavedSearch, SavedSearchAlertUpdate } from '@/types/alert';
import type {
  ExternalBidListResponse,
  ExternalBidSearchInput,
  ExternalSourceInfo,
  ExternalSourceListResponse,
} from '@/types/externalBid';

const API_BASE_URL = '/server';

interface UserPreference {
  preference_id: string;
  user_id: string;
  search_conditions: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

interface Bookmark {
  bookmark_id: string;
  user_id: string;
  bid_notice_no: string;
  bid_notice_name: string;
  bid_notice_ord?: string;
  status: string;
  bid_price?: number;
  notes?: string;
  created_at: string;
  updated_at?: string;
}

class BackendApiService {
  private getAuthHeaders(): HeadersInit {
    const token = AuthService.getToken();
    return {
      'Content-Type': 'application/json',
      ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
    };
  }

  private async authFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
    const response = await fetch(input, init);
    if (response.status === 401) {
      AuthService.triggerExpired();
    }
    return response;
  }

  async searchBids(params: BidSearchParams): Promise<BidApiResponse> {
    // Backend handles comma-separated regions/industries in a single query
    return this.fetchSingleSearch(params);
  }

  private async fetchSingleSearch(params: BidSearchParams): Promise<BidApiResponse> {
    const searchParams = {
      inqryDiv: params.inqryDiv,
      inqryBgnDt: params.inqryBgnDt,
      inqryEndDt: params.inqryEndDt,
      prtcptLmtRgnNm: params.prtcptLmtRgnNm,
      cnstrtsiteRgnNm: params.cnstrtsiteRgnNm,
      indstrytyNm: params.indstrytyNm,
      presmptPrceBgn: params.presmptPrceBgn,
      presmptPrceEnd: params.presmptPrceEnd,
      bidClseExcpYn: params.bidClseExcpYn,
      useLocationFilter: params.useLocationFilter,
      incntvRgnOnly: params.incntvRgnOnly,
      jntcontrctDutyRgnOnly: params.jntcontrctDutyRgnOnly,
      mfrcFldNm: params.mfrcFldNm,
      subsiCnsttyNm: params.subsiCnsttyNm,
      orderBy: params.orderBy,
      orderDir: params.orderDir,
      numOfRows: params.numOfRows || 100,
      pageNo: params.pageNo || 1,
    };

    const response = await this.authFetch(`${API_BASE_URL}/bids/search`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
      body: JSON.stringify(searchParams),
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || 'Search failed');
    }

    const data = await response.json();
    
    // Transform backend response to frontend format
    return {
      response: {
        header: {
          resultCode: '00',
          resultMsg: 'SUCCESS',
        },
        body: {
          items: data.items || [],
          numOfRows: data.numOfRows,
          pageNo: data.pageNo,
          totalCount: data.totalCount,
        },
      },
    };
  }

  private licenseCatalogPromise: Promise<LicenseCatalogEntry[]> | null = null;

  /** 업종 목록 (실제 등록기준 업종명 + 업종별 주력분야). 세션 동안 한 번만 받는다. 실패하면 다음 호출에 다시 시도. */
  getLicenseCatalog(): Promise<LicenseCatalogEntry[]> {
    if (!this.licenseCatalogPromise) {
      this.licenseCatalogPromise = (async () => {
        const response = await this.authFetch(`${API_BASE_URL}/bids/license-catalog`, {
          headers: this.getAuthHeaders(),
        });
        if (!response.ok) throw new Error('업종 목록을 불러오지 못했습니다');
        const data: { items?: LicenseCatalogEntry[] } = await response.json();
        return data.items ?? [];
      })().catch((error: unknown) => {
        this.licenseCatalogPromise = null;
        throw error;
      });
    }
    return this.licenseCatalogPromise;
  }

  async getBidDetail(bidNtceNo: string, bidNtceOrd: string = '000'): Promise<BidItem | null> {
    const url = new URL(`${window.location.origin}${API_BASE_URL}/bids/${bidNtceNo}/detail`);
    url.searchParams.append('bidNtceOrd', bidNtceOrd);

    const response = await this.authFetch(url.toString(), {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });

    if (response.status === 404) return null;
    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || '공고 상세 조회 실패');
    }
    return response.json();
  }

  /**
   * 공고 첨부파일 목록 (공고 첨부 + e발주 첨부, 실패 시 서버가 legacy URL로 대체).
   * /bids/{bidNtceNo}/attachments 는 고정 하위 경로라 /bids/{bidNtceNo}/results 등과 충돌하지 않는다.
   */
  async getBidAttachments(
    bidNtceNo: string,
    bidNtceOrd: string = '000',
    bidType: BidType = 'cnstwk',
  ): Promise<BidAttachmentsResponse> {
    const url = new URL(
      `${window.location.origin}${API_BASE_URL}/bids/${encodeURIComponent(bidNtceNo)}/attachments`,
    );
    url.searchParams.append('bidNtceOrd', bidNtceOrd);
    url.searchParams.append('bidType', bidType);

    const response = await this.authFetch(url.toString(), {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || '첨부파일 조회 실패');
    }
    return response.json();
  }

  /**
   * 외부기관(비-나라장터) 공고 조회.
   *
   * /bids 가 아니라 /external-bids 다 — /bids/{bidNtceNo}/results 가변 경로가
   * /bids/external/... 을 가로채기 때문에 백엔드에서 프리픽스를 분리했다.
   */
  async searchExternalBids(
    input: ExternalBidSearchInput,
    pageNo: number = 1,
    numOfRows: number = 100,
  ): Promise<ExternalBidListResponse> {
    const query = buildExternalBidQuery(input, pageNo, numOfRows);
    const url = `${API_BASE_URL}/external-bids?${query.toString()}`;

    const response = await this.authFetch(url, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || '외부기관 공고 조회 실패');
    }
    return response.json();
  }

  async getExternalSources(): Promise<ExternalSourceInfo[]> {
    const response = await this.authFetch(`${API_BASE_URL}/external-bids/sources`, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || '기관 목록 조회 실패');
    }
    const data: ExternalSourceListResponse = await response.json();
    return data.sources;
  }

  async getBidAValue(bidNtceNo: string, bidType: string = 'cnstwk'): Promise<BidAValueItem | null> {
    // bid_type을 쿼리 스트링으로 추가합니다.
    const url = new URL(`${window.location.origin}${API_BASE_URL}/bids/a-value/${bidNtceNo}/`);
    url.searchParams.append('bid_type', bidType);

    const response = await this.authFetch(url.toString(), {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });

    if (response.status === 404) {
      return null;
    }

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || 'A값 조회 실패');
    }

    const data = await response.json();
    // 백엔드에서 BidAValueItem 객체를 바로 반환한다고 가정합니다.
    return data;
  }

  async savePreference(searchConditions: Record<string, unknown>): Promise<UserPreference> {
    const response = await this.authFetch(`${API_BASE_URL}/preferences`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
      body: JSON.stringify({ search_conditions: searchConditions }),
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || 'Failed to save preference');
    }

    return response.json();
  }

  async getPreference(): Promise<UserPreference | null> {
    const response = await this.authFetch(`${API_BASE_URL}/preferences`, {
      headers: this.getAuthHeaders(),
    });

    if (response.status === 404) {
      return null;
    }

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || 'Failed to get preference');
    }

    return response.json();
  }

  async createSavedSearch(searchName: string, filters: Record<string, unknown>): Promise<SavedSearch> {
    const response = await this.authFetch(`${API_BASE_URL}/preferences/searches`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
      body: JSON.stringify({ search_name: searchName, filters }),
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || 'Failed to create saved search');
    }

    return response.json();
  }

  async getSavedSearches(): Promise<SavedSearch[]> {
    const response = await this.authFetch(`${API_BASE_URL}/preferences/searches`, {
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || 'Failed to get saved searches');
    }

    return response.json();
  }

  async deleteSavedSearch(searchId: string): Promise<void> {
    const response = await this.authFetch(`${API_BASE_URL}/preferences/searches/${searchId}`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || 'Failed to delete saved search');
    }
  }

  async updateSavedSearchAlert(searchId: string, update: SavedSearchAlertUpdate): Promise<SavedSearch> {
    const response = await this.authFetch(`${API_BASE_URL}/preferences/searches/${searchId}`, {
      method: 'PATCH',
      headers: this.getAuthHeaders(),
      body: JSON.stringify(update),
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(typeof error.detail === 'string' ? error.detail : '알림 설정 저장 실패');
    }

    return response.json();
  }

  async getApiKeys(): Promise<ApiKey[]> {
    const response = await this.authFetch(`${API_BASE_URL}/alerts/keys`, {
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || 'API 키 조회 실패');
    }

    return response.json();
  }

  async createApiKey(name: string): Promise<ApiKeyCreated> {
    const response = await this.authFetch(`${API_BASE_URL}/alerts/keys`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
      body: JSON.stringify({ name }),
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(typeof error.detail === 'string' ? error.detail : 'API 키 발급 실패');
    }

    return response.json();
  }

  async revokeApiKey(keyId: string): Promise<void> {
    const response = await this.authFetch(`${API_BASE_URL}/alerts/keys/${keyId}`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || 'API 키 폐기 실패');
    }
  }

  async createBookmark(
    bidNoticeNo: string,
    bidNoticeName: string,
    options?: { notes?: string; status?: string; bid_price?: number; bid_notice_ord?: string }
  ): Promise<Bookmark> {
    const response = await this.authFetch(`${API_BASE_URL}/bids/bookmarks`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
      body: JSON.stringify({
        bid_notice_no: bidNoticeNo,
        bid_notice_name: bidNoticeName,
        bid_notice_ord: options?.bid_notice_ord,
        status: options?.status || 'interested',
        bid_price: options?.bid_price,
        notes: options?.notes,
      }),
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || 'Failed to create bookmark');
    }

    return response.json();
  }

  async getBookmarks(params: {
    status?: string;
    page?: number;
    pageSize?: number;
    sortField?: BookmarkSortField;
    sortDir?: BookmarkSortDir;
    opengStatus?: BookmarkOpengStatus;
  } = {}): Promise<PaginatedBookmarks> {
    const url = new URL(`${window.location.origin}${API_BASE_URL}/bids/bookmarks`);
    if (params.status) url.searchParams.set('bookmark_status', params.status);
    if (params.page) url.searchParams.set('page', String(params.page));
    if (params.pageSize) url.searchParams.set('page_size', String(params.pageSize));
    if (params.sortField) url.searchParams.set('sort_field', params.sortField);
    if (params.sortDir) url.searchParams.set('sort_dir', params.sortDir);
    if (params.opengStatus && params.opengStatus !== 'all') {
      url.searchParams.set('openg_status', params.opengStatus);
    }
    const response = await this.authFetch(url.toString(), {
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || 'Failed to get bookmarks');
    }

    return response.json();
  }

  async updateBookmark(
    bookmarkId: string,
    data: { status?: string; bid_price?: number; notes?: string }
  ): Promise<BookmarkWithStatus> {
    const response = await this.authFetch(`${API_BASE_URL}/bids/bookmarks/${bookmarkId}`, {
      method: 'PATCH',
      headers: this.getAuthHeaders(),
      body: JSON.stringify(data),
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || 'Failed to update bookmark');
    }

    return response.json();
  }

  async deleteBookmark(bookmarkId: string): Promise<void> {
    const response = await this.authFetch(`${API_BASE_URL}/bids/bookmarks/${bookmarkId}`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || 'Failed to delete bookmark');
    }
  }

  // --- Estimate Rate API ---

  async getEstimateRate(params: {
    region?: string;
    industry?: string;
    industryField?: string;
    contractMethod?: string;
    presmptPrce?: number;
    prefer?: 'avg' | 'median';
  }): Promise<EstimateRateResponse> {
    const url = new URL(`${window.location.origin}${API_BASE_URL}/bids/estimate-rate`);
    if (params.region) url.searchParams.append('region', params.region);
    if (params.industry) url.searchParams.append('industry', params.industry);
    if (params.industryField) url.searchParams.append('industry_field', params.industryField);
    if (params.contractMethod) url.searchParams.append('contract_method', params.contractMethod);
    if (params.presmptPrce != null && Number.isFinite(params.presmptPrce)) {
      url.searchParams.append('presmpt_prce', String(Math.trunc(params.presmptPrce)));
    }
    url.searchParams.append('prefer', params.prefer ?? 'median');

    const response = await this.authFetch(url.toString(), {
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      throw new Error('사정율 조회 실패');
    }
    return response.json();
  }

  async getEstimateRateDistribution(params: {
    region?: string;
    industry?: string;
    industryField?: string;
    contractMethod?: string;
    presmptPrce?: number;
    limit?: number;
  }): Promise<EstimateRateDistributionResponse> {
    const url = new URL(`${window.location.origin}${API_BASE_URL}/bids/estimate-rate/distribution`);
    if (params.region) url.searchParams.append('region', params.region);
    if (params.industry) url.searchParams.append('industry', params.industry);
    if (params.industryField) url.searchParams.append('industry_field', params.industryField);
    if (params.contractMethod) url.searchParams.append('contract_method', params.contractMethod);
    if (params.presmptPrce != null && Number.isFinite(params.presmptPrce)) {
      url.searchParams.append('presmpt_prce', String(Math.trunc(params.presmptPrce)));
    }
    if (params.limit) url.searchParams.append('limit', String(params.limit));

    const response = await this.authFetch(url.toString(), {
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      throw new Error('사정율 분포 조회 실패');
    }
    return response.json();
  }

  async getStrategyBand(): Promise<StrategyBandResponse> {
    const url = `${window.location.origin}${API_BASE_URL}/bids/strategy-band`;
    const response = await this.authFetch(url, { headers: this.getAuthHeaders() });
    if (!response.ok) {
      throw new Error('추천 밴드 조회 실패');
    }
    return response.json();
  }

  // --- Bid Results API ---

  async getBidResults(bidNtceNo: string, bidNtceOrd: string = '000'): Promise<BidResultResponse> {
    const url = new URL(`${window.location.origin}${API_BASE_URL}/bids/${bidNtceNo}/results`);
    url.searchParams.append('bidNtceOrd', bidNtceOrd);
    const response = await this.authFetch(url.toString(), {
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || '개찰결과 조회 실패');
    }

    return response.json();
  }

  // --- Business Profile API ---

  async getBusinessProfile(): Promise<BusinessProfile | null> {
    const response = await this.authFetch(`${API_BASE_URL}/profile/business`, {
      headers: this.getAuthHeaders(),
    });

    if (response.status === 404) return null;

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || '사업자정보 조회 실패');
    }

    return response.json();
  }

  async updateBusinessProfile(data: Partial<BusinessProfile>): Promise<BusinessProfile> {
    const response = await this.authFetch(`${API_BASE_URL}/profile/business`, {
      method: 'PUT',
      headers: this.getAuthHeaders(),
      body: JSON.stringify(data),
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || '사업자정보 수정 실패');
    }

    return response.json();
  }

  // --- Location API ---

  async getLocation(): Promise<UserLocation | null> {
    const response = await this.authFetch(`${API_BASE_URL}/locations`, {
      headers: this.getAuthHeaders(),
    });

    if (response.status === 404) {
      return null;
    }

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || '소재지 조회 실패');
    }

    return response.json();
  }

  async setLocation(locationName: string): Promise<UserLocation> {
    const response = await this.authFetch(`${API_BASE_URL}/locations`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
      body: JSON.stringify({ location_name: locationName }),
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || '소재지 등록 실패');
    }

    return response.json();
  }

  async deleteLocation(): Promise<void> {
    const response = await this.authFetch(`${API_BASE_URL}/locations`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || '소재지 삭제 실패');
    }
  }

  // --- Regions API ---

  async getBidRegions(bidNtceNo: string, bidNtceOrd: string = '000'): Promise<PrtcptPsblRgnItem[]> {
    const url = new URL(`${window.location.origin}${API_BASE_URL}/bids/${bidNtceNo}/regions`);
    url.searchParams.append('bidNtceOrd', bidNtceOrd);

    const response = await this.authFetch(url.toString(), {
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      return [];
    }

    return response.json();
  }

  // --- Sync API ---

  async triggerSync(days: number = 30): Promise<void> {
    const response = await this.authFetch(`${API_BASE_URL}/bids/sync?days=${days}`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || '동기화 실패');
    }
  }
}

export const backendApi = new BackendApiService();
