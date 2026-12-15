import { useEffect, useState } from 'react';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { TagInput } from '@/components/ui/tag-input';
import { ALERT_RULE_FIELDS, normalizeAlertRules } from '@/lib/alertRules';
import { backendApi } from '@/lib/backendApi';
import type { AlertRuleKey, AlertRules, SavedSearch } from '@/types/alert';

interface SavedSearchAlertDialogProps {
  search: SavedSearch | null;
  onClose: () => void;
  onSaved: (updated: SavedSearch) => void;
}

/** 저장검색의 신규공고 알림 on/off 와 개인 규칙 편집. */
export function SavedSearchAlertDialog({ search, onClose, onSaved }: SavedSearchAlertDialogProps) {
  const [enabled, setEnabled] = useState(false);
  const [rules, setRules] = useState<AlertRules>(normalizeAlertRules(undefined));
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!search) return;
    setEnabled(search.alert_enabled);
    setRules(normalizeAlertRules(search.alert_rules));
  }, [search]);

  const updateRule = (key: AlertRuleKey, values: string[]) =>
    setRules((prev) => ({ ...prev, [key]: values }));

  const handleSave = async () => {
    if (!search) return;
    try {
      setSaving(true);
      const updated = await backendApi.updateSavedSearchAlert(search.search_id, {
        alert_enabled: enabled,
        alert_rules: normalizeAlertRules(rules),
      });
      onSaved(updated);
      toast.success('알림 설정이 저장되었습니다');
      onClose();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : '알림 설정 저장 실패');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={search !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-lg max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>신규공고 알림 · {search?.search_name}</DialogTitle>
          <DialogDescription>
            알림을 켠 이후 새로 수집된 공고 중 이 검색 조건과 아래 규칙을 모두 만족하는 공고가
            알림 API(/alerts/new-bids)로 제공됩니다.
          </DialogDescription>
        </DialogHeader>

        <div className="flex items-center justify-between rounded-md border p-3">
          <Label htmlFor="alert-enabled" className="font-medium">알림 받기</Label>
          <Switch id="alert-enabled" checked={enabled} onCheckedChange={setEnabled} />
        </div>

        <div className="space-y-4">
          {ALERT_RULE_FIELDS.map((field) => (
            <div key={field.key} className="space-y-1">
              <Label>{field.label}</Label>
              <TagInput
                placeholder={field.placeholder}
                tags={rules[field.key]}
                onChange={(values) => updateRule(field.key, values)}
              />
              <p className="text-xs text-gray-500">{field.help}</p>
            </div>
          ))}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose}>취소</Button>
          <Button onClick={handleSave} disabled={saving}>{saving ? '저장 중...' : '저장'}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
