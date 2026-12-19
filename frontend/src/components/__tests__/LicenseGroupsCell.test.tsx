import { describe, it, expect } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { LicenseGroupsCell } from '../LicenseGroupsCell';

const text = (html: string) => html.replace(/<[^>]+>/g, '');

describe('LicenseGroupsCell', () => {
  it('그룹마다 한 줄, 번호와 + 로 AND 를 보여준다', () => {
    const html = renderToStaticMarkup(
      <LicenseGroupsCell
        bid={{
          lcnsLmtGrps: [
            { grpNo: '1', lcnss: [{ nm: '조경공사업', mfrcFlds: [] }] },
            {
              grpNo: '2',
              lcnss: [
                { nm: '조경식재ㆍ시설물공사업', mfrcFlds: ['조경식재공사'] },
                { nm: '상ㆍ하수도설비공사업', mfrcFlds: [] },
              ],
            },
          ],
        }}
      />,
    );

    expect(html.match(/<li/g)?.length).toBe(2);
    expect(text(html)).toContain('①조경공사업');
    expect(text(html)).toContain('②조경식재ㆍ시설물공사업 (조경식재공사) + 상ㆍ하수도설비공사업');
    expect(html).toContain('title="① 조경공사업 또는 ② 조경식재ㆍ시설물공사업(주력 조경식재공사) + 상ㆍ하수도설비공사업"');
  });

  it('그룹이 하나면 번호를 붙이지 않는다', () => {
    const html = renderToStaticMarkup(
      <LicenseGroupsCell bid={{ lcnsLmtGrps: [{ grpNo: '1', lcnss: [{ nm: '나무병원(1종)', mfrcFlds: [] }] }] }} />,
    );

    expect(text(html)).toBe('나무병원(1종)');
  });

  it('그룹 정보가 없으면 기존 평면 목록으로 표시한다', () => {
    const html = renderToStaticMarkup(
      <LicenseGroupsCell bid={{ permsnIndstrytyListNms: '조경공사업, 토목공사업', indstrytyMfrcFldListNms: '토공사' }} />,
    );

    expect(text(html)).toBe('조경공사업, 토목공사업토공사');
  });

  it('아무 정보도 없으면 - 를 표시한다', () => {
    expect(text(renderToStaticMarkup(<LicenseGroupsCell bid={{}} />))).toBe('-');
  });
});
