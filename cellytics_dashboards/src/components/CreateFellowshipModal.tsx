/**
 * CREATE FELLOWSHIP MODAL COMPONENT
 * 
 * Simple modal form to create a new fellowship.
 * Used by zonal admin to add fellowships to their zone.
 * 
 * Usage:
 *   <CreateFellowshipModal
 *     isOpen={showModal}
 *     onClose={() => setShowModal(false)}
 *     onSubmit={handleCreateFellowship}
 *     isLoading={isLoading}
 *   />
 */

import { useState, type FormEvent } from 'react';
import { Button } from './Button';
import { ErrorAlert } from './ErrorAlert';

interface CreateFellowshipModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (name: string, location?: string, leader_phone?: string) => Promise<any>;
  isLoading?: boolean;
  error?: string | null;
}

export function CreateFellowshipModal({
  isOpen,
  onClose,
  onSubmit,
  isLoading = false,
  error,
}: CreateFellowshipModalProps) {
  const [formData, setFormData] = useState({ name: '', location: '', leader_phone: '' });
  const [confirmation, setConfirmation] = useState<{ login_code?: string; leader_phone?: string } | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setLocalError(null);

    if (!formData.name.trim()) {
      setLocalError('Fellowship name is required');
      return;
    }

    try {
      const result = await onSubmit(
        formData.name,
        formData.location || undefined,
        formData.leader_phone || undefined
      );
      setFormData({ name: '', location: '', leader_phone: '' });

      if (result && typeof result === 'object' && 'login_code' in result) {
        setConfirmation({ login_code: result.login_code, leader_phone: formData.leader_phone || undefined });
      } else {
        onClose();
      }
    } catch (err) {
      setLocalError(err instanceof Error ? err.message : 'Failed to create fellowship');
    }
  };

  const handleClose = () => {
    setFormData({ name: '', location: '', leader_phone: '' });
    setLocalError(null);
    setConfirmation(null);
    onClose();
  };

  return (
    <>
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-black/50 z-40"
        onClick={handleClose}
      ></div>

      {/* Modal */}
      <div className="fixed inset-0 flex items-center justify-center z-50 p-4">
        <div className="bg-white rounded-lg shadow-xl max-w-sm w-full">
          {/* Header */}
          <div className="px-6 py-4 border-b border-gray-200 flex items-center justify-between">
            <h2 className="text-xl font-bold text-navy">Create New Fellowship</h2>
            <button
              onClick={handleClose}
              className="text-gray-500 hover:text-gray-700 text-2xl"
            >
              x
            </button>
          </div>

          {/* Body */}
          <form onSubmit={handleSubmit} className="px-6 py-6 space-y-4">
            {/* Error Alert */}
            {(error || localError) && (
              <ErrorAlert message={(error || localError) ?? ''} onClose={() => setLocalError(null)} />
            )}

            {/* Fellowship Name */}
            <div>
              <label htmlFor="name" className="block text-sm font-medium text-gray-700 mb-1">
                Fellowship Name *
              </label>
              <input
                id="name"
                type="text"
                value={formData.name}
                onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                placeholder="e.g., Grace Fellowship"
                className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-gold focus:border-transparent outline-none"
                disabled={isLoading}
              />
            </div>

            {/* Location */}
            <div>
              <label htmlFor="location" className="block text-sm font-medium text-gray-700 mb-1">
                Location (Optional)
              </label>
              <input
                id="location"
                type="text"
                value={formData.location}
                onChange={(e) => setFormData({ ...formData, location: e.target.value })}
                placeholder="e.g., Bamenda"
                className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-gold focus:border-transparent outline-none"
                disabled={isLoading}
              />
            </div>
            {/* Leader Phone (optional) */}
            <div>
              <label htmlFor="leader_phone" className="block text-sm font-medium text-gray-700 mb-1">
                Leader Phone (Optional)
              </label>
              <input
                id="leader_phone"
                type="text"
                value={formData.leader_phone}
                onChange={(e) => setFormData({ ...formData, leader_phone: e.target.value })}
                placeholder="e.g., +237699000000"
                className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-gold focus:border-transparent outline-none"
                disabled={isLoading}
              />
            </div>
      {confirmation && (
        <div className="fixed inset-0 flex items-center justify-center z-60 p-4">
          <div className="bg-white rounded-lg shadow-xl max-w-md w-full p-6">
            <h3 className="text-lg font-semibold text-navy mb-2">Fellowship Created</h3>
            <p className="text-sm text-slate-600 mb-4">The fellowship was created successfully.</p>
            {confirmation.login_code && (
              <div className="mb-3 p-3 bg-slate-50 rounded">
                <p className="text-sm text-slate-700">Login Code: <strong className="text-navy">{confirmation.login_code}</strong></p>
                <p className="text-sm text-slate-600">Default PIN: <strong className="text-navy">123456</strong></p>
                {confirmation.leader_phone && (
                  <p className="text-sm text-slate-600">Leader Phone: {confirmation.leader_phone}</p>
                )}
              </div>
            )}
            <div className="flex justify-end mt-4">
              <Button
                onClick={() => {
                  setConfirmation(null);
                  onClose();
                }}
              >
                OK
              </Button>
            </div>
          </div>
        </div>
      )}

            {/* Buttons */}
            <div className="flex gap-3 pt-4">
              <Button
                variant="secondary"
                onClick={handleClose}
                disabled={isLoading}
                className="flex-1"
              >
                Cancel
              </Button>
              <Button
                type="submit"
                loading={isLoading}
                disabled={isLoading}
                className="flex-1"
              >
                Create Fellowship
              </Button>
            </div>
          </form>
        </div>
      </div>
    </>
  );
}
