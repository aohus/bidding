import { describe, it, expect } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { SubsiCnsttysCell } from '../SubsiCnsttysCell';

const text = (html: string) => html.replace(/<[^>]+>/g, '');

describe('SubsiCnsttysCell', () => {
  it('부공종과 평가비율을 한 줄씩, 검색한 업종은 강조한다', () => {
    const html = renderToStaticMarkup(
      <SubsiCnsttysCell
        subsiCnsttys={[
          { nm: '조경식재ㆍ시설물공사업', evlRt: '12' },
          { nm: '철강구조물공사업', evlRt: null },
        ]}
        terms={['조경식재ㆍ시설물공사업']}
      />,
    );

    expect(html.match(/<li/g)?.length).toBe(2);
    expect(text(html)).toContain('조경식재ㆍ시설물공사업 12%');
    expect(text(html)).toContain('철강구조물공사업');
    expect(html).toMatch(/<li[^>]*aria-current="true"[^>]*>.*조경식재ㆍ시설물공사업/);
  });

  it('부공종이 없으면 - 를 표시한다', () => {
    expect(text(renderToStaticMarkup(<SubsiCnsttysCell subsiCnsttys={[]} terms={[]} />))).toBe('-');
    expect(text(renderToStaticMarkup(<SubsiCnsttysCell subsiCnsttys={null} terms={[]} />))).toBe('-');
  });
});
