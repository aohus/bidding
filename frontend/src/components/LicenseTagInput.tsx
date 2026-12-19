import React, { useId, useMemo, useState } from 'react';
import { X } from 'lucide-react';
import type { LicenseCatalogEntry } from '@/types/bid';
import { catalogEntry, formatLicenseTag, parseLicenseTag, suggestLicenses } from '@/lib/licenseTags';

interface LicenseTagInputProps {
  tags: string[];
  onChange: (tags: string[]) => void;
  catalog: LicenseCatalogEntry[];
  /** 업종을 고른 뒤 그 업종의 주력분야를 고를 수 있게 한다 (보유 업종 칸). */
  withMfrc?: boolean;
  placeholder?: string;
  ariaLabel: string;
  disabled?: boolean;
  /** 목록을 못 불러왔을 때만 true — 직접 입력을 받아 검색이 막히지 않게 한다 (부분일치로 검색됨). */
  allowFreeText?: boolean;
}

/**
 * 업종 입력: 일부를 입력하면 실제 등록기준 업종명을 제안하고, 목록에서만 고른다.
 * 목록을 못 불러왔으면(allowFreeText) 직접 입력을 허용해 검색이 막히지 않게 한다.
 */
export function LicenseTagInput({
  tags,
  onChange,
  catalog,
  withMfrc = false,
  placeholder,
  ariaLabel,
  disabled,
  allowFreeText = false,
}: LicenseTagInputProps) {
  const listId = useId();
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const [isOpen, setIsOpen] = useState(false);
  const [hint, setHint] = useState('');

  const selectedNames = useMemo(() => tags.map((t) => parseLicenseTag(t, catalog).name), [tags, catalog]);
  const suggestions = useMemo(
    () => suggestLicenses(catalog, query, selectedNames),
    [catalog, query, selectedNames],
  );
  const isCatalogReady = catalog.length > 0;
  const showList = isOpen && suggestions.length > 0;

  const select = (name: string) => {
    if (!selectedNames.includes(name)) onChange([...tags, name]);
    setQuery('');
    setActive(0);
    setHint('');
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.nativeEvent.isComposing) return;
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (!showList) {
        setIsOpen(true); // 닫혀 있으면 열기만 한다
        return;
      }
      const step = e.key === 'ArrowDown' ? 1 : -1;
      setActive((i) => (i + step + suggestions.length) % suggestions.length);
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (showList && suggestions[active]) select(suggestions[active].nm);
      else if (allowFreeText && query.trim()) select(query.trim());
      else if (query.trim() && !isCatalogReady) setHint('업종 목록을 불러오는 중입니다. 잠시 후 다시 선택해 주세요.');
      else if (query.trim()) setHint('목록에 있는 업종만 고를 수 있습니다. 일부만 입력해 아래 목록에서 선택하세요.');
    } else if (e.key === 'Escape') {
      setIsOpen(false);
    } else if (e.key === 'Backspace' && !query && tags.length > 0) {
      onChange(tags.slice(0, -1));
    }
  };

  const toggleMfrc = (index: number, field: string) => {
    const { name, mfrc } = parseLicenseTag(tags[index], catalog);
    const next = mfrc.includes(field) ? mfrc.filter((m) => m !== field) : [...mfrc, field];
    onChange(tags.map((t, i) => (i === index ? formatLicenseTag(name, next) : t)));
  };

  return (
    <div className={`relative ${disabled ? 'opacity-50 pointer-events-none' : ''}`}>
      <div className="flex flex-wrap gap-2 p-1.5 border rounded-md focus-within:ring-1 focus-within:ring-ring bg-background min-h-[40px] items-center">
        {tags.map((tag, index) => {
          const { name, mfrc } = parseLicenseTag(tag, catalog);
          const entry = catalogEntry(tag, catalog);
          const isUnknown = isCatalogReady && !entry;
          const fields = withMfrc ? entry?.mfrcFlds ?? [] : [];
          return (
            <span
              key={`${name}-${index}`}
              className={`inline-flex flex-col gap-1 rounded-md px-2 py-1 text-xs ${
                isUnknown ? 'border border-amber-400 bg-amber-50' : 'bg-secondary'
              }`}
              title={isUnknown ? '목록에 없는 업종 — 부분일치로 검색됩니다. 목록에서 다시 고르는 것을 권장합니다.' : undefined}
            >
              <span className="inline-flex items-center gap-1 font-medium">
                {name}
                {isUnknown && <span className="text-amber-700">(목록 외)</span>}
                <button
                  type="button"
                  aria-label={`${name} 삭제`}
                  onClick={() => onChange(tags.filter((_, i) => i !== index))}
                  className="hover:text-destructive"
                >
                  <X size={12} />
                </button>
              </span>
              {fields.length > 0 && (
                <span className="inline-flex flex-wrap items-center gap-1" role="group" aria-label={`${name} 주력분야`}>
                  <span className="text-muted-foreground">주력</span>
                  {fields.map((field) => {
                    const isOn = mfrc.includes(field);
                    return (
                      <button
                        key={field}
                        type="button"
                        aria-pressed={isOn}
                        onClick={() => toggleMfrc(index, field)}
                        className={`rounded border px-1.5 py-0.5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring ${
                          isOn ? 'border-orange-500 bg-orange-50 text-orange-700' : 'border-gray-300 text-gray-500'
                        }`}
                      >
                        {field}
                      </button>
                    );
                  })}
                  {mfrc.length === 0 && <span className="text-muted-foreground">(미선택 = 주력 무관)</span>}
                </span>
              )}
            </span>
          );
        })}
        <input
          role="combobox"
          aria-label={ariaLabel}
          aria-expanded={showList}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={showList ? `${listId}-${active}` : undefined}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setActive(0);
            setIsOpen(true);
            setHint('');
          }}
          onFocus={() => setIsOpen(true)}
          onBlur={() => {
            setIsOpen(false);
            setQuery('');
          }}
          onKeyDown={handleKeyDown}
          placeholder={tags.length === 0 ? placeholder : ''}
          className="flex-1 min-w-[120px] bg-transparent outline-none text-sm h-7 px-1"
          disabled={disabled}
        />
      </div>
      {showList && (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-20 mt-1 max-h-72 w-full overflow-auto rounded-md border bg-popover p-1 text-sm shadow-md"
        >
          {suggestions.map((entry, i) => (
            <li
              key={entry.nm}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault();
                select(entry.nm);
              }}
              onMouseEnter={() => setActive(i)}
              className={`cursor-pointer rounded px-2 py-1.5 ${i === active ? 'bg-accent' : ''}`}
            >
              <span className="font-medium">{entry.nm}</span>
              {entry.code && <span className="ml-1 text-xs text-muted-foreground">{entry.code}</span>}
              {entry.mfrcFlds.length > 0 && (
                <span className="block text-xs text-orange-600">주력: {entry.mfrcFlds.join(', ')}</span>
              )}
            </li>
          ))}
        </ul>
      )}
      {hint && <p className="mt-1 text-xs text-destructive">{hint}</p>}
    </div>
  );
}
