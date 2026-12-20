import { describe, it, expect, vi } from 'vitest';
import { saveBookmark, bookmarkSaveMessage, BookmarkSaveApi } from '../bookmarkSave';

const BID = { bidNtceNo: 'R26BK01902988', bidNtceNm: '2027년 미르스타디움 조경유지관리', bidNtceOrd: '000' };

function fakeApi(): BookmarkSaveApi & {
  createBookmark: ReturnType<typeof vi.fn>;
  updateBookmark: ReturnType<typeof vi.fn>;
} {
  return {
    createBookmark: vi.fn(async (_no: string, _nm: string, opts?: { status?: string }) => ({
      bookmark_id: 'new-id',
      status: opts?.status ?? 'interested',
    })),
    updateBookmark: vi.fn(async (id: string, data: { status?: string }) => ({
      bookmark_id: id,
      status: data.status ?? 'interested',
    })),
  };
}

describe('saveBookmark', () => {
  it('관심공고를 투찰가와 함께 투찰완료로 저장하면 새로 만들지 않고 상태·가격을 갱신한다', async () => {
    const api = fakeApi();

    const result = await saveBookmark(api, BID, { bookmarkId: 'b1', status: 'interested' }, 'bid_completed', 350722827);

    expect(api.createBookmark).not.toHaveBeenCalled();
    expect(api.updateBookmark).toHaveBeenCalledWith('b1', { status: 'bid_completed', bid_price: 350722827 });
    expect(result).toEqual({ outcome: 'updated', bookmark: { bookmarkId: 'b1', status: 'bid_completed' } });
  });

  it('관심공고를 가격 없이 투찰완료로 바꾸면 bid_price 를 보내지 않는다', async () => {
    const api = fakeApi();

    await saveBookmark(api, BID, { bookmarkId: 'b1', status: 'interested' }, 'bid_completed');

    expect(api.updateBookmark).toHaveBeenCalledWith('b1', { status: 'bid_completed' });
  });

  it('이미 투찰완료인 공고에 투찰가를 다시 입력하면 가격을 고친다', async () => {
    const api = fakeApi();

    const result = await saveBookmark(api, BID, { bookmarkId: 'b1', status: 'bid_completed' }, 'bid_completed', 352000000);

    expect(api.updateBookmark).toHaveBeenCalledWith('b1', { status: 'bid_completed', bid_price: 352000000 });
    expect(result.outcome).toBe('updated');
  });

  it('같은 상태로 가격 없이 다시 저장하면 아무 요청도 보내지 않는다', async () => {
    const api = fakeApi();

    const result = await saveBookmark(api, BID, { bookmarkId: 'b1', status: 'interested' }, 'interested');

    expect(api.createBookmark).not.toHaveBeenCalled();
    expect(api.updateBookmark).not.toHaveBeenCalled();
    expect(result).toEqual({ outcome: 'unchanged', bookmark: { bookmarkId: 'b1', status: 'interested' } });
  });

  it('투찰완료 공고에서 관심공고를 눌러도 관심으로 되돌리지 않는다 (투찰완료 시각 보존)', async () => {
    const api = fakeApi();

    const result = await saveBookmark(api, BID, { bookmarkId: 'b1', status: 'bid_completed' }, 'interested');

    expect(api.updateBookmark).not.toHaveBeenCalled();
    expect(api.createBookmark).not.toHaveBeenCalled();
    expect(result).toEqual({ outcome: 'unchanged', bookmark: { bookmarkId: 'b1', status: 'bid_completed' } });
  });

  it('북마크가 없으면 새로 만든다', async () => {
    const api = fakeApi();

    const result = await saveBookmark(api, BID, null, 'bid_completed', 350722827);

    expect(api.updateBookmark).not.toHaveBeenCalled();
    expect(api.createBookmark).toHaveBeenCalledWith(BID.bidNtceNo, BID.bidNtceNm, {
      status: 'bid_completed',
      bid_price: 350722827,
      bid_notice_ord: '000',
    });
    expect(result).toEqual({ outcome: 'created', bookmark: { bookmarkId: 'new-id', status: 'bid_completed' } });
  });
});

describe('bookmarkSaveMessage', () => {
  it.each([
    ['created', 'interested', '관심공고로 저장했습니다'],
    ['created', 'bid_completed', '투찰완료로 저장했습니다'],
    ['updated', 'interested', '관심공고로 변경했습니다'],
    ['updated', 'bid_completed', '투찰완료로 저장했습니다'],
    ['unchanged', 'interested', '이미 관심공고로 저장되어 있습니다'],
    ['unchanged', 'bid_completed', '이미 투찰완료로 저장되어 있습니다'],
  ] as const)('%s + 저장 후 %s → %s', (outcome, status, expected) => {
    expect(bookmarkSaveMessage({ outcome, bookmark: { bookmarkId: 'b1', status } })).toBe(expected);
  });
});
