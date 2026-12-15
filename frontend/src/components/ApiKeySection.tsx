import { useEffect, useState } from 'react';
import { Copy, KeyRound, Trash2 } from 'lucide-react';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { backendApi } from '@/lib/backendApi';
import type { ApiKey } from '@/types/alert';

const KEY_NAME_MAX = 50;

function formatDate(value: string | null): string {
  return value ? new Date(value).toLocaleString() : '-';
}

/** 개인 서버가 알림 API(/alerts/*)를 호출할 때 쓰는 API 키 관리. */
export function ApiKeySection() {
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [name, setName] = useState('');
  const [creating, setCreating] = useState(false);
  const [issuedKey, setIssuedKey] = useState<string | null>(null);

  const loadKeys = async () => {
    try {
      setKeys(await backendApi.getApiKeys());
    } catch {
      toast.error('API 키 목록을 불러오지 못했습니다');
    }
  };

  useEffect(() => {
    loadKeys();
  }, []);

  const handleCreate = async () => {
    const trimmed = name.trim();
    if (!trimmed) return;
    try {
      setCreating(true);
      const created = await backendApi.createApiKey(trimmed);
      setIssuedKey(created.key);
      setName('');
      await loadKeys();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'API 키 발급 실패');
    } finally {
      setCreating(false);
    }
  };

  const handleRevoke = async (key: ApiKey) => {
    if (!confirm(`'${key.name}' 키를 폐기할까요? 이 키를 쓰는 서버는 더 이상 호출할 수 없습니다.`)) return;
    try {
      await backendApi.revokeApiKey(key.key_id);
      setKeys((prev) => prev.filter((k) => k.key_id !== key.key_id));
      toast.success('폐기되었습니다');
    } catch {
      toast.error('폐기에 실패했습니다');
    }
  };

  const handleCopy = async () => {
    if (!issuedKey) return;
    try {
      await navigator.clipboard.writeText(issuedKey);
      toast.success('복사되었습니다');
    } catch {
      toast.error('복사에 실패했습니다. 직접 선택해 복사하세요');
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-lg flex items-center gap-2">
          <KeyRound className="h-5 w-5" /> 알림 API 키
        </CardTitle>
        <p className="text-sm text-gray-600">
          개인 서버에서 신규공고·마감임박·개찰결과 알림 API를 호출할 때 <code>X-API-Key</code> 헤더로 사용합니다.
        </p>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex gap-2">
          <Input
            placeholder="키 이름 (예: 홈서버)"
            value={name}
            maxLength={KEY_NAME_MAX}
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.nativeEvent.isComposing) handleCreate();
            }}
          />
          <Button onClick={handleCreate} disabled={creating || !name.trim()}>
            {creating ? '발급 중...' : '발급'}
          </Button>
        </div>

        {keys.length === 0 ? (
          <p className="text-sm text-gray-500">발급된 키가 없습니다</p>
        ) : (
          <ul className="divide-y border rounded-md">
            {keys.map((key) => (
              <li key={key.key_id} className="flex items-center justify-between p-3">
                <div className="min-w-0">
                  <p className="font-medium truncate">{key.name}</p>
                  <p className="text-xs text-gray-500">
                    <code>{key.key_prefix}…</code> · 발급 {formatDate(key.created_at)} · 최근 사용{' '}
                    {formatDate(key.last_used_at)}
                  </p>
                </div>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`${key.name} 키 폐기`}
                  className="text-gray-400 hover:text-red-500"
                  onClick={() => handleRevoke(key)}
                >
                  <Trash2 className="h-4 w-4" />
                </Button>
              </li>
            ))}
          </ul>
        )}
      </CardContent>

      <Dialog open={issuedKey !== null} onOpenChange={(open) => !open && setIssuedKey(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>API 키가 발급되었습니다</DialogTitle>
            <DialogDescription>
              이 키는 지금 한 번만 표시됩니다. 안전한 곳에 저장하세요.
            </DialogDescription>
          </DialogHeader>
          <div className="flex gap-2">
            <Input readOnly value={issuedKey ?? ''} className="font-mono text-xs" onFocus={(e) => e.target.select()} />
            <Button variant="outline" size="icon" aria-label="키 복사" onClick={handleCopy}>
              <Copy className="h-4 w-4" />
            </Button>
          </div>
          <DialogFooter>
            <Button onClick={() => setIssuedKey(null)}>확인</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
