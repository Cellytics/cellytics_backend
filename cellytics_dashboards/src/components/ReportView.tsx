'use client';

/**
 * One cell report, laid out for a pastor to read, approve or send back.
 */

import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Button } from '@/components/Button';
import { ErrorAlert } from '@/components/ErrorAlert';
import { LoadingSpinner } from '@/components/LoadingSpinner';
import { SuccessAlert } from '@/components/SuccessAlert';
import { ReportEditor } from '@/components/admin/ReportEditor';
import { useAuth } from '@/context/AuthContext';
import { apiClient, downloadFile, getErrorMessage, mediaUrl } from '@/lib/api';
import { formatDate, formatMoney, formatNumber } from '@/utils/format';
import type { ReportDetail, ReviewStatus } from '@/types/report';

const REVIEWERS = ['senior_cell_leader', 'fellowship_pastor', 'zonal_pastor', 'zonal_admin', 'system_admin'];

const FINANCES: [keyof ReportDetail, string][] = [
  ['finance_offerings', 'Offerings'],
  ['finance_tithes', 'Tithes'],
  ['finance_thanksgiving', 'Thanksgiving'],
  ['finance_seed', 'Seed'],
  ['finance_partnership', 'Partnership'],
  ['finance_first_fruits', 'First fruits'],
];

export function ReviewBadge({ status }: { status: ReviewStatus }) {
  const style: Record<ReviewStatus, string> = {
    pending: 'bg-slate-100 text-slate-700',
    approved: 'bg-forest-green/15 text-emerald-800',
    changes_requested: 'bg-orange-accent/15 text-orange-800',
  };
  const label: Record<ReviewStatus, string> = {
    pending: 'To review',
    approved: 'Approved',
    changes_requested: 'Sent back',
  };
  return <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${style[status]}`}>{label[status]}</span>;
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-lg border border-gray-200 bg-white p-5">
      <h2 className="mb-3 font-serif text-lg text-navy">{title}</h2>
      {children}
    </section>
  );
}

function Figure({ label, value }: { label: string; value: string | number }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="text-lg font-semibold tabular-nums text-navy">{value}</dd>
    </div>
  );
}

function Text({ label, value }: { label: string; value: string | null }) {
  if (!value?.trim()) return null;
  return (
    <div>
      <h3 className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</h3>
      <p className="mt-1 whitespace-pre-line text-sm leading-relaxed text-slate-800">{value}</p>
    </div>
  );
}

function ReviewPanel({ report, onDone }: { report: ReportDetail; onDone: (r: ReportDetail, msg: string) => void }) {
  const [remark, setRemark] = useState('');
  const [busy, setBusy] = useState<'approve' | 'request_changes' | null>(null);
  const [error, setError] = useState<string | null>(null);

  const submit = async (action: 'approve' | 'request_changes') => {
    if (action === 'request_changes' && !remark.trim()) {
      setError('Say what the leader should change before sending it back.');
      return;
    }
    setBusy(action);
    setError(null);
    try {
      const { data } = await apiClient.post<ReportDetail & { leader_notified: boolean }>(
        `/api/reports/${report.id}/review`,
        { action, remark: remark.trim() || null }
      );
      const who = data.leader_notified ? 'The cell leader has been notified.' : 'The cell has no leader account to notify.';
      onDone(data, action === 'approve' ? `Report approved. ${who}` : `Report sent back. ${who}`);
      setRemark('');
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  return (
    <Section title="Your review">
      {report.review_status !== 'pending' && (
        <p className="mb-3 text-sm text-slate-600">
          {report.review_status === 'approved' ? 'Approved' : 'Sent back'}
          {report.reviewed_by_name ? ` by ${report.reviewed_by_name}` : ''} on {formatDate(report.reviewed_at, true)}.
          You can change the decision below.
        </p>
      )}
      {error && <ErrorAlert message={error} onClose={() => setError(null)} />}
      <label htmlFor="remark" className="text-sm text-slate-700">
        Remark for the cell leader
      </label>
      <textarea
        id="remark"
        rows={3}
        value={remark}
        onChange={(e) => setRemark(e.target.value)}
        placeholder="Optional when approving. Needed when sending back, e.g. the photos are from another week."
        className="mt-1 w-full text-sm"
        maxLength={2000}
      />
      <div className="mt-3 flex flex-wrap gap-2">
        <Button onClick={() => submit('approve')} loading={busy === 'approve'} disabled={busy !== null}>
          Approve
        </Button>
        <Button
          variant="secondary"
          onClick={() => submit('request_changes')}
          loading={busy === 'request_changes'}
          disabled={busy !== null}
        >
          Send back for changes
        </Button>
      </div>
      <p className="mt-2 text-xs text-slate-500">
        The leader gets your remark as a message in the app. A report sent back can be corrected and resubmitted.
      </p>
    </Section>
  );
}

export function ReportView({ reportId }: { reportId: string }) {
  const { user } = useAuth();
  const [report, setReport] = useState<ReportDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [correcting, setCorrecting] = useState(false);
  const router = useRouter();

  const load = useCallback(async () => {
    try {
      const { data } = await apiClient.get<ReportDetail>(`/api/reports/${reportId}`);
      setReport(data);
    } catch (err) {
      setError(getErrorMessage(err));
    }
  }, [reportId]);

  useEffect(() => {
    load();
  }, [load]);

  const downloadPdf = async () => {
    setDownloading(true);
    try {
      await downloadFile(`/api/reports/${reportId}/pdf`, {}, 'cell-report.pdf');
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setDownloading(false);
    }
  };

  if (!report) {
    return error ? <ErrorAlert message={error} /> : <LoadingSpinner />;
  }

  const money = (v: number | undefined) => formatMoney(v, report.currency);
  const canReview = !!user && REVIEWERS.includes(user.role);
  const isSystemAdmin = user?.role === 'system_admin';

  const deleteReport = async () => {
    if (!window.confirm(`Delete this report from ${report.cell_name} for good? This cannot be undone.`)) return;
    try {
      await apiClient.delete(`/api/reports/${report.id}`);
      router.replace('/dashboard/reports');
    } catch (err) {
      setError(getErrorMessage(err));
    }
  };

  return (
    <div className="space-y-5">
      {success && <SuccessAlert message={success} onClose={() => setSuccess(null)} />}
      {error && <ErrorAlert message={error} onClose={() => setError(null)} />}

      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-sm text-slate-500">
            {report.fellowship_name} · {report.senior_cell_name}
          </p>
          <h1 className="mt-1 font-serif text-3xl text-navy">{report.cell_name}</h1>
          <p className="mt-1 text-sm text-slate-600">
            {report.cell_leader_name ? `${report.cell_leader_name} · ` : ''}Meeting on {formatDate(report.meeting_date)}
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
            <ReviewBadge status={report.review_status} />
            <span
              className={`rounded-full px-2.5 py-0.5 font-semibold ${
                report.status === 'late' ? 'bg-gold/20 text-navy' : 'bg-slate-100 text-slate-700'
              }`}
            >
              {report.status === 'late' ? 'Submitted late' : 'On time'}
            </span>
            <span className="text-slate-500">Submitted {formatDate(report.submitted_at, true)}</span>
            {report.edit_count > 0 && <span className="text-slate-500">· edited {report.edit_count}×</span>}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {isSystemAdmin && <Button variant="secondary" onClick={() => setCorrecting(true)}>Correct</Button>}
          <Button variant="secondary" onClick={downloadPdf} loading={downloading}>
            Download PDF
          </Button>
          {isSystemAdmin && <Button variant="danger" onClick={deleteReport}>Delete</Button>}
        </div>
      </header>

      {correcting && (
        <ReportEditor
          report={report}
          onClose={() => setCorrecting(false)}
          onSaved={(updated) => { setReport(updated); setSuccess('Report corrected.'); }}
        />
      )}

      {report.review_remark && report.review_status === 'changes_requested' && (
        <div className="rounded-lg border border-orange-accent/30 bg-orange-accent/10 px-4 py-3 text-sm text-slate-800">
          <p className="font-medium">Sent back{report.reviewed_by_name ? ` by ${report.reviewed_by_name}` : ''}:</p>
          <p className="mt-1 whitespace-pre-line">{report.review_remark}</p>
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          <Section title="Attendance">
            <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <Figure label="Total" value={formatNumber(report.total_attendance)} />
              <Figure label="First timers" value={report.first_timers} />
              <Figure label="New members" value={report.new_members} />
              <Figure label="Filled with the Holy Ghost" value={report.filled_holy_ghost} />
              <Figure label="Souls won" value={report.souls_won} />
              <Figure label="Saved in meeting" value={report.number_saved} />
              <Figure label="Retained" value={report.souls_retained} />
              <Figure label="On tracker" value={report.souls_on_tracker} />
            </dl>
          </Section>

          <Section title="Photos">
            {report.photos.length === 0 ? (
              <p className="text-sm text-slate-500">No photos were attached.</p>
            ) : (
              <div className="grid gap-4 sm:grid-cols-2">
                {report.photos.map((photo) => (
                  <figure key={photo.url}>
                    <a href={mediaUrl(photo.url)} target="_blank" rel="noreferrer">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={mediaUrl(photo.url)}
                        alt={`Meeting photo, ${report.cell_name}`}
                        className="aspect-[4/3] w-full rounded-md border border-gray-200 object-cover"
                        loading="lazy"
                      />
                    </a>
                    <figcaption className="mt-1.5 text-xs text-slate-500">
                      {photo.taken_at ? `Taken ${formatDate(photo.taken_at, true)}` : 'Date not recorded'}
                      {photo.source ? ` · ${photo.source === 'camera' ? 'camera' : 'from gallery'}` : ''}
                    </figcaption>
                  </figure>
                ))}
              </div>
            )}
          </Section>

          {(report.bible_class_teachers.length > 0 || report.activities.length > 0) && (
            <Section title="The meeting">
              <div className="grid gap-5 sm:grid-cols-2">
                {report.bible_class_teachers.length > 0 && (
                  <div>
                    <h3 className="text-xs font-medium uppercase tracking-wide text-slate-500">Bible class teachers</h3>
                    <ul className="mt-1 space-y-0.5 text-sm text-slate-800">
                      {report.bible_class_teachers.map((t) => (
                        <li key={t}>{t}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {report.activities.length > 0 && (
                  <div>
                    <h3 className="text-xs font-medium uppercase tracking-wide text-slate-500">Activities</h3>
                    <ul className="mt-1 space-y-0.5 text-sm text-slate-800">
                      {report.activities.map((a, i) => (
                        <li key={i} className="flex justify-between gap-3">
                          <span>
                            {a.activity_name}
                            {a.handler ? <span className="text-slate-500"> · {a.handler}</span> : null}
                          </span>
                          {a.duration_minutes > 0 && (
                            <span className="tabular-nums text-slate-500">{a.duration_minutes} min</span>
                          )}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </Section>
          )}

          {report.soul_winning_records.length > 0 && (
            <Section title="Souls won">
              <table className="w-full text-sm">
                <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="py-1 font-medium">Name</th>
                    <th className="py-1 font-medium">Phone</th>
                    <th className="py-1 font-medium">Follow up</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {report.soul_winning_records.map((s, i) => (
                    <tr key={i}>
                      <td className="py-1.5">
                        {s.name}
                        {s.is_first_timer && <span className="ml-1.5 text-xs text-slate-500">first timer</span>}
                      </td>
                      <td className="py-1.5 tabular-nums">{s.phone || '—'}</td>
                      <td className="py-1.5">{s.follow_up_date ? formatDate(s.follow_up_date) : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Section>
          )}

          {[report.testimonies, report.challenges, report.monthly_plans, report.other_info].some((t) => t?.trim()) && (
            <Section title="Notes from the leader">
              <div className="space-y-4">
                <Text label="Testimonies" value={report.testimonies} />
                <Text label="Challenges" value={report.challenges} />
                <Text label="Plans" value={report.monthly_plans} />
                <Text label="Other" value={report.other_info} />
              </div>
            </Section>
          )}
        </div>

        <div className="space-y-5">
          <Section title="Finances">
            <dl className="space-y-1.5 text-sm">
              {FINANCES.map(([key, label]) => (
                <div key={key} className="flex justify-between">
                  <dt className="text-slate-600">{label}</dt>
                  <dd className="tabular-nums text-slate-900">{money(report[key] as number | undefined)}</dd>
                </div>
              ))}
              <div className="flex justify-between border-t border-gray-200 pt-2 font-semibold">
                <dt className="text-navy">Total</dt>
                <dd className="tabular-nums text-navy">{money(report.finance_total)}</dd>
              </div>
            </dl>
            {report.finance_collected_by && (
              <p className="mt-3 text-xs text-slate-500">Collected by {report.finance_collected_by}</p>
            )}
          </Section>

          {canReview && (
            <ReviewPanel
              report={report}
              onDone={(updated, message) => {
                setReport(updated);
                setSuccess(message);
              }}
            />
          )}
        </div>
      </div>
    </div>
  );
}
