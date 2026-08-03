import { useState } from 'react';
import { Button } from './Button';
import { ErrorAlert } from './ErrorAlert';

interface Props {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (name: string, leader_phone?: string) => Promise<any>;
  isLoading?: boolean;
  error?: string | null;
}

export function CreateSeniorCellModal({ isOpen, onClose, onSubmit, isLoading = false, error }: Props) {
  const [formData, setFormData] = useState({ name: '', leader_phone: '' });
  const [localError, setLocalError] = useState<string | null>(null);
  const [confirmation, setConfirmation] = useState<{ login_code?: string; leader_phone?: string } | null>(null);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLocalError(null);
    if (!formData.name.trim()) {
      setLocalError('Senior cell name is required');
      return;
    }

    try {
      const result = await onSubmit(formData.name, formData.leader_phone || undefined);
      setFormData({ name: '', leader_phone: '' });
      setConfirmation({ login_code: result?.login_code, leader_phone: formData.leader_phone || undefined });
    } catch (err) {
      setLocalError(err instanceof Error ? err.message : 'Failed to create senior cell');
    }
  };

  return (
    <>
      <div className="fixed inset-0 bg-black/50 z-40" onClick={onClose}></div>
      <div className="fixed inset-0 flex items-center justify-center z-50 p-4">
        <div className="bg-white rounded-lg shadow-xl max-w-sm w-full">
          <div className="px-6 py-4 border-b border-gray-200 flex items-center justify-between">
            <h2 className="text-xl font-bold text-navy">Create Senior Cell</h2>
            <button onClick={onClose} className="text-gray-500 hover:text-gray-700 text-2xl">x</button>
          </div>

          <form onSubmit={handleSubmit} className="px-6 py-6 space-y-4">
            {(error || localError) && (
              <ErrorAlert message={(error || localError) ?? ''} onClose={() => setLocalError(null)} />
            )}

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Senior Cell Name *</label>
              <input value={formData.name} onChange={(e) => setFormData({ ...formData, name: e.target.value })} className="w-full px-4 py-2 border rounded" disabled={isLoading} />
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Leader Phone (Optional)</label>
              <input value={formData.leader_phone} onChange={(e) => setFormData({ ...formData, leader_phone: e.target.value })} placeholder="e.g., +237699000000" className="w-full px-4 py-2 border rounded" disabled={isLoading} />
            </div>

            <div className="flex gap-3 pt-4">
              <Button variant="secondary" onClick={onClose} disabled={isLoading} className="flex-1">Cancel</Button>
              <Button type="submit" loading={isLoading} className="flex-1">Create</Button>
            </div>
          </form>
        </div>
      </div>

      {confirmation && (
        <div className="fixed inset-0 flex items-center justify-center z-60 p-4">
          <div className="bg-white rounded-lg shadow-xl max-w-md w-full p-6">
            <h3 className="text-lg font-semibold text-navy mb-2">Senior Cell Created</h3>
            {confirmation.login_code && (
              <div className="mb-3 p-3 bg-slate-50 rounded">
                <p className="text-sm text-slate-700">Login Code: <strong className="text-navy">{confirmation.login_code}</strong></p>
                <p className="text-sm text-slate-600">Default PIN: <strong className="text-navy">123456</strong></p>
                {confirmation.leader_phone && <p className="text-sm text-slate-600">Leader Phone: {confirmation.leader_phone}</p>}
              </div>
            )}
            <div className="flex justify-end mt-4">
              <Button onClick={() => { setConfirmation(null); onClose(); }}>OK</Button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

export default CreateSeniorCellModal;
