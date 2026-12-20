import { useEffect, useState } from 'react';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { BidAValueItem, BidItem } from '@/types/bid';
import { calculateOptimalBidPrice } from '@/lib/bidCalculations';
import { describeBandBasis } from '@/lib/bidStrategy';
import { useStrategyBand } from '@/hooks/useStrategyBand';
import { backendApi } from '@/lib/backendApi';
import { BookmarkStatus, ExistingBookmark, bookmarkSaveMessage, saveBookmark } from '@/lib/bookmarkSave';
import { Calculator, ExternalLink, Info, Star, CheckCircle } from 'lucide-react';
import { toast } from 'sonner';
import EstimateRateDistributionDialog from '@/components/EstimateRateDistributionDialog';
import BidAttachmentList from '@/components/BidAttachmentList';
import BidRegionInfo from '@/components/BidRegionInfo';


interface BidCalculatorProps {
  bid: BidItem | null;
  aValueItem: BidAValueItem | null;
  isOpen: boolean;
  onClose: () => void;
  /** 이 공고의 기존 북마크. 있으면 저장 시 새로 만들지 않고 상태·투찰가를 갱신한다. */
  bookmark?: ExistingBookmark | null;
  /** 저장 직후 북마크 상태 — 부모가 bookmark prop 을 최신으로 유지하도록 알린다. */
  onBookmarkSaved?: (bookmark: ExistingBookmark) => void;
}

export default function BidCalculator({
  bid,
  aValueItem,
  isOpen,
  onClose,
  bookmark,
  onBookmarkSaved,
}: BidCalculatorProps) {
  const [showBidPriceInput, setShowBidPriceInput] = useState(false);
  const [bidPriceInput, setBidPriceInput] = useState('');
  const [bookmarkSaving, setBookmarkSaving] = useState(false);
  // 유사 공고 사정율 표본 수 — '과거 분포' 보기 버튼 노출용 (추천가 계산에는 쓰지 않음)
  const [distributionSampleSize, setDistributionSampleSize] = useState(0);
  const [distributionOpen, setDistributionOpen] = useState(false);
  const strategyBand = useStrategyBand(isOpen);

  useEffect(() => {
    setDistributionSampleSize(0);
    if (!bid || !isOpen) {
      return;
    }
    let cancelled = false;
    const presmptPrce = Number(bid.presmptPrce);
    backendApi
      .getEstimateRate({
        region: bid.prtcptPsblRgnNms,
        industry: bid.permsnIndstrytyListNms,
        industryField: bid.indstrytyMfrcFldListNms,
        contractMethod: bid.cntrctCnclsMthdNm,
        presmptPrce: Number.isFinite(presmptPrce) && presmptPrce > 0 ? presmptPrce : undefined,
        prefer: 'median',
      })
      .then((res) => {
        if (cancelled) return;
        setDistributionSampleSize(res.sample_size);
      })
      .catch(() => {
        if (cancelled) return;
      });
    return () => {
      cancelled = true;
    };
  }, [bid, isOpen]);

  const handleSaveBookmark = async (status: BookmarkStatus, bidPrice?: number) => {
    if (!bid) return;
    try {
      setBookmarkSaving(true);
      const result = await saveBookmark(backendApi, bid, bookmark, status, bidPrice);
      const message = bookmarkSaveMessage(result);
      if (result.outcome === 'unchanged') {
        toast.info(message);
      } else {
        toast.success(message);
      }
      onBookmarkSaved?.(result.bookmark);
      setShowBidPriceInput(false);
      setBidPriceInput('');
    } catch (error: unknown) {
      if (error instanceof Error && error.message.includes('already exists')) {
        toast.error('이미 저장된 공고입니다');
      } else {
        toast.error('저장에 실패했습니다');
      }
    } finally {
      setBookmarkSaving(false);
    }
  };

  const handleBidCompletedWithPrice = () => {
    const price = parseInt(bidPriceInput.replace(/,/g, ''), 10);
    if (!price || price <= 0) {
      toast.error('투찰가를 입력해주세요');
      return;
    }
    handleSaveBookmark('bid_completed', price);
  };

  const handleBidCompletedWithoutPrice = () => {
    handleSaveBookmark('bid_completed');
  };

  const formatPct = (value: number, digits = 3) => `${(value * 100).toFixed(digits)}%`;

  if (!bid) return null;

  const result = calculateOptimalBidPrice({
    basisAmount: aValueItem?.bssamt,
    fallbackBasisAmount: bid.asignBdgtAmt,
    aValueItem,
    sucsfbidLwltRate: bid.sucsfbidLwltRate,
    sucsfbidMthdNm: bid.sucsfbidMthdNm,
    strategyBand: strategyBand.ratios,
  });
  const bandBasis = describeBandBasis(strategyBand);

  const formatPrice = (price: string | undefined) => {
    const num = parseFloat(price || '0');
    return num.toLocaleString();
  };

  return (
    <Dialog open={isOpen} onOpenChange={onClose}>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <div className="flex items-center gap-2">
            <Calculator className="h-5 w-5 text-blue-600" />
            <DialogTitle>공고 상세 및 투찰가 분석</DialogTitle>
          </div>
          <DialogDescription className="font-semibold text-gray-700">
            {bid.bidNtceNm}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-6">
          {/* 0. 입찰공고 페이지 링크 - 최상단 배치 */}
          {bid.bidNtceDtlUrl && (
            <a
              href={bid.bidNtceDtlUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-2 p-3 bg-blue-50 border border-blue-200 rounded-lg hover:bg-blue-100 transition-colors"
            >
              <ExternalLink className="h-5 w-5 text-blue-600 shrink-0" />
              <p className="text-sm font-semibold text-blue-800">나라장터 입찰공고 페이지 바로가기</p>
            </a>
          )}

          {/* 1. 공고 기본 정보 */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-md flex items-center gap-2">
                <Info className="h-4 w-4" />
                공고 기본 정보
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-2 gap-x-8 gap-y-2 text-sm">
                <div className="flex justify-between">
                  <span className="text-muted-foreground">공고번호</span>
                  <span className="font-medium">{bid.bidNtceNo}-{bid.bidNtceOrd}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">공고기관</span>
                  <span className="font-medium">{bid.ntceInsttNm}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">수요기관</span>
                  <span className="font-medium">{bid.dminsttNm || '-'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">입찰방식</span>
                  <span className="font-medium">{bid.bidMethdNm || '-'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">계약체결방법</span>
                  <span className="font-medium">{bid.cntrctCnclsMthdNm || '-'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">주공종명</span>
                  <span className="font-medium">{bid.mainCnsttyNm || '-'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">입찰마감</span>
                  <span className="font-medium">{bid.bidClseDt || '-'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">개찰일시</span>
                  <span className="font-medium">{bid.opengDt || '-'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">예산금액</span>
                  <span className="font-medium">{formatPrice(bid.bdgtAmt)}원</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">추정가격</span>
                  <span className="font-medium">{formatPrice(bid.presmptPrce)}원</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">낙찰하한율</span>
                  <span className="font-medium">{bid.sucsfbidLwltRate || '-'}%</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">예정가격 결정방식</span>
                  <span className="font-medium">{bid.prearngPrceDcsnMthdNm || '-'}</span>
                </div>
                <div className="col-span-2 flex justify-between">
                  <span className="text-muted-foreground shrink-0">낙찰방법</span>
                  <span className="font-medium text-right max-w-[70%] truncate" title={bid.sucsfbidMthdNm || '-'}>{bid.sucsfbidMthdNm || '-'}</span>
                </div>
                {bid.prtcptPsblRgnNms && (
                  <div className="col-span-2 flex justify-between">
                    <span className="text-muted-foreground">참가가능지역</span>
                    <span className="font-medium text-right max-w-[70%]">{bid.prtcptPsblRgnNms}</span>
                  </div>
                )}
              </div>
            </CardContent>
          </Card>

          {/* 1-1. 가산지역 · 공동도급 의무지역 · 부공종 */}
          <BidRegionInfo bid={bid} />

          {/* 2. 입찰 서류 목록 (첨부파일 API, 실패 시 공고 원문 서류) */}
          <BidAttachmentList bid={bid} isOpen={isOpen} />

          {/* 3. 투찰가 분석 결과 */}
          <Card className="border-blue-100 shadow-sm">
            <CardHeader>
              <CardTitle className="text-lg">분석된 최적 투찰 가격</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {result.ok ? (
                <>
                  {/* fallback 경고 */}
                  {result.usedFallback && (
                    <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg text-sm">
                      <p className="font-semibold text-amber-800">배정예산금액 기반 추정</p>
                      <p className="text-amber-700">기초금액 미공개로 배정예산금액을 사용했습니다. 참고용으로만 활용하세요.</p>
                    </div>
                  )}
                  {/* 추천 투찰금액 */}
                  <div className="p-5 bg-blue-600 text-white rounded-xl shadow-inner text-center">
                    <p className="text-sm text-blue-200 mb-1">추천 투찰금액 (추정치)</p>
                    <p className="text-2xl font-bold">{result.optimalBidPrice.toLocaleString()}원</p>
                    <div className="flex justify-center gap-6 mt-2 text-sm text-blue-200">
                      <span title="추천 투찰금액 ÷ 추정 예정가격 (나라장터 개찰결과 투찰률과 같은 기준)">
                        투찰률 {result.bidRate.toFixed(3)}%
                      </span>
                      <span className="text-blue-300" title="추천 투찰금액 ÷ 기초금액">
                        기초대비 {result.basisBidRate.toFixed(3)}%
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-blue-300">
                      {`${result.note} (마진 ${result.margin})`}
                    </p>
                    <p className="mt-2 text-[11px] text-blue-200/80">
                      투찰률은 추정 예정가격(기초금액 × 목표 사정율) 대비입니다. 예정가격은 개찰 시 추첨으로 확정되므로 실제 투찰률·낙찰하한가는 다를 수 있습니다.
                    </p>
                  </div>

                  {/* 추천 투찰 구간 */}
                  <div className="p-3 bg-blue-50 border border-blue-200 rounded-lg text-sm text-center">
                    <p className="text-xs text-muted-foreground mb-1">
                      추천 투찰 구간 (사정율 {formatPct(result.reserveRateBand.low, 2)} ~ {formatPct(result.reserveRateBand.high, 2)})
                    </p>
                    <p className="font-bold text-blue-800">
                      {result.recommendedRange.low.toLocaleString()}원 ~ {result.recommendedRange.high.toLocaleString()}원
                    </p>
                    <p className="mt-1 text-[11px] text-muted-foreground">
                      경쟁 투찰이 몰리는 사정율 100% 부근을 피한 구간 · {bandBasis}
                    </p>
                  </div>

                  {/* 산출 근거 */}
                  <div className="grid grid-cols-2 gap-3 text-sm">
                    <div className="p-3 bg-gray-50 rounded-lg">
                      <p className="text-xs text-muted-foreground">
                        {result.usedFallback ? '배정예산금액 (fallback)' : '기초금액'}
                      </p>
                      <p className="font-bold text-gray-800">{result.basisAmount.toLocaleString()}원</p>
                    </div>
                    <div className="p-3 bg-gray-50 rounded-lg">
                      <p className="text-xs text-muted-foreground">낙찰하한율</p>
                      <p className="font-bold text-gray-800">{result.lowerLimitRate}%</p>
                    </div>
                    <div className="p-3 bg-gray-50 rounded-lg">
                      <div className="flex items-center justify-between mb-1">
                        <p className="text-xs text-muted-foreground flex items-center gap-1">
                          <span>목표 사정율</span>
                          <span className="inline-block px-1.5 py-0.5 rounded text-[10px] bg-blue-100 text-blue-700">
                            {result.targetRateSource === 'manual' ? '수동' : '전략 밴드'}
                          </span>
                        </p>
                        {distributionSampleSize > 0 && (
                          <button
                            type="button"
                            onClick={() => setDistributionOpen(true)}
                            className="text-[10px] text-blue-600 hover:underline"
                          >
                            과거 분포
                          </button>
                        )}
                      </div>
                      <p className="font-bold text-gray-800">{formatPct(result.expectedReserveRate)}</p>
                      <p className="text-[10px] text-muted-foreground mt-0.5">
                        사정율은 추첨이라 예측 불가 · 예비가격 ±{result.reserveRangePercent}%{' '}
                        {result.reserveRangeAssumed ? '가정 (공고 정보 없음)' : '기준'}
                      </p>
                    </div>
                    <div className="p-3 bg-gray-50 rounded-lg">
                      <p className="text-xs text-muted-foreground">A값</p>
                      <p className="font-bold text-gray-800">{result.aValue.toLocaleString()}원</p>
                    </div>
                    <div className="p-3 bg-gray-50 rounded-lg">
                      <p className="text-xs text-muted-foreground">추정 예정가격</p>
                      <p className="font-bold text-gray-800">
                        {result.expectedPresumedPrice.toLocaleString()}원
                      </p>
                    </div>
                    <div className="col-span-2 p-3 bg-gray-50 rounded-lg">
                      <p className="text-xs text-muted-foreground">추정 낙찰하한가</p>
                      <p className="font-bold text-gray-800">
                        {result.estimatedLowerBound.toLocaleString()}원
                      </p>
                    </div>
                  </div>
                </>
              ) : (
                <div className="p-5 bg-amber-50 border border-amber-200 rounded-xl text-center">
                  <p className="text-sm font-semibold text-amber-800 mb-1">추천 불가</p>
                  <p className="text-sm text-amber-700">{result.ok === false ? result.error : ''}</p>
                </div>
              )}
            </CardContent>
          </Card>

          {/* 액션 버튼 */}
          <div className="space-y-2 pt-4">
            {!showBidPriceInput ? (
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  className="flex-1"
                  disabled={bookmarkSaving}
                  onClick={() => handleSaveBookmark('interested')}
                >
                  <Star className="mr-2 h-4 w-4" />
                  관심공고
                </Button>
                <Button
                  variant="default"
                  className="flex-1 bg-green-600 hover:bg-green-700"
                  disabled={bookmarkSaving}
                  onClick={() => setShowBidPriceInput(true)}
                >
                  <CheckCircle className="mr-2 h-4 w-4" />
                  투찰완료
                </Button>
                <Button variant="secondary" className="sm:w-24" onClick={onClose}>
                  닫기
                </Button>
              </div>
            ) : (
              <div className="space-y-2 p-3 bg-green-50 border border-green-200 rounded-lg">
                <div className="flex items-center gap-2">
                  <Input
                    placeholder="투찰가를 입력하세요 (원)"
                    value={bidPriceInput}
                    onChange={(e) => setBidPriceInput(e.target.value)}
                    className="flex-1"
                    type="number"
                    autoFocus
                  />
                  <Button
                    disabled={bookmarkSaving}
                    className="bg-green-600 hover:bg-green-700"
                    onClick={handleBidCompletedWithPrice}
                  >
                    투찰완료 저장
                  </Button>
                </div>
                <div className="flex gap-2">
                  <Button
                    variant="outline"
                    className="flex-1"
                    disabled={bookmarkSaving}
                    onClick={handleBidCompletedWithoutPrice}
                  >
                    가격 없이 저장
                  </Button>
                  <Button
                    variant="ghost"
                    onClick={() => {
                      setShowBidPriceInput(false);
                      setBidPriceInput('');
                    }}
                  >
                    취소
                  </Button>
                </div>
              </div>
            )}
          </div>
        </div>
      </DialogContent>
      <EstimateRateDistributionDialog
        isOpen={distributionOpen}
        onClose={() => setDistributionOpen(false)}
        query={{
          region: bid.prtcptPsblRgnNms,
          industry: bid.permsnIndstrytyListNms,
          industryField: bid.indstrytyMfrcFldListNms,
          contractMethod: bid.cntrctCnclsMthdNm,
          presmptPrce: (() => {
            const n = Number(bid.presmptPrce);
            return Number.isFinite(n) && n > 0 ? n : undefined;
          })(),
        }}
      />
    </Dialog>
  );
}
