'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { ErrorAlert } from '@/components/ErrorAlert';
import { SuccessAlert } from '@/components/SuccessAlert';
import { LoadingSpinner } from '@/components/LoadingSpinner';
import { Button } from '@/components/Button';
import { useAuth } from '@/context/AuthContext';
import { apiClient, getErrorMessage } from '@/lib/api';
import { formatMoney, formatNumber } from '@/utils/format';

interface Activity {
  activity_name: string;
  duration_minutes: number;
  handler?: string | null;
}

interface SoulRecord {
  name: string;
  phone?: string | null;
  is_first_timer?: boolean;
  follow_up_date?: string | null;
  response?: string | null;
}

interface ReportDetail {
  id: string;
  cell_name: string;
  senior_cell_name: string;
  fellowship_name: string;
  status: string;
  meeting_date: string;
  week_start_date: string;
  submitted_at: string | null;
  submission_deadline: string | null;
  meeting_week: string | null;
  meeting_type: string | null;
  meeting_duration: number | null;
  bible_class_teachers: string[];
  activities: Activity[];
  total_attendance: number;
  first_timers: number;
  new_members: number;
  number_saved: number;
  filled_holy_ghost: number;
  souls_won: number;
  souls_retained: number;
  souls_on_tracker: number;
  finance_oblation: number;
  finance_offerings: number;
  finance_tithes: number;
  finance_thanksgiving: number;
  finance_seed: number;
  finance_partnership: number;
  finance_first_fruits: number;
  finance_total: number;
  finance_collected_by: string | null;
  testimonies: string | null;
  monthly_plans: string | null;
  challenges: string | null;
  soul_winning_records: SoulRecord[];
  pastors_remarks: string | null;
  other_info: string | null;
  photo_urls: string[];
}

const PASTOR_ROLES = ['fellowship_pastor', 'zonal_pastor', 'zonal_admin', 'system_admin'];

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-lg border border-gray-200 bg-white p-5 shadow-sm">
      <h2 className="mb-3 font-serif text-base font-bold text-navy">{title}</h2>
      {children}
    </section>
  );
}

function Stat({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="rounded-md bg-slate-50 p-3">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="text-lg font-bold text-navy">{value}</p>
    </div>
  );
}

function Text({ value }: { value: string | null }) {
  return value ? <p className="whitespace-pre-wrap text-sm text-slate-700">{value}</p> : <p className="text-sm text-slate-400">—</p>;
}

export default function CellReportDetailPage() {
  const { user } = useAuth();
  const params = useParams();
  const fellowshipId = params?.id as string;
  const reportId = params?.reportId as string;

  const [report, setReport] = useState<ReportDetail | null>(null);
  const [remarks, setRemarks] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const canRemark = !!user && PASTOR_ROLES.includes(user.role);

  useEffect(() => {
    if (!reportId) return;
    apiClient
      .get<ReportDetail>(`/api/reports/${reportId}`)
      .then(({ data }) => {
        setReport(data);
        setRemarks(data.pastors_remarks ?? '');
      })
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setIsLoading(false));
  }, [reportId]);

  const saveRemarks = async () => {
    setSaving(true);
    setError(null);
    try {
      const { data } = await apiClient.patch<{ pastors_remarks: string | null }>(
        `/api/reports/${reportId}/pastors-remarks`,
        { pastors_remarks: remarks }
      );
      setReport((r) => (r ? { ...r, pastors_remarks: data.pastors_remarks } : r));
      setSuccess("Pastor's remarks saved.");
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  if (isLoading) {
    return (
      <div className="flex h-screen items-center justify-center">
        <LoadingSpinner />
      </div>
    );
  }

  if (!report) {
    return (
      <div className="p-5">
        <ErrorAlert message={error || 'Report not found'} />
      </div>
    );
  }

  const finances: [string, number][] = [
    ['Oblation', report.finance_oblation],
    ['Offerings', report.finance_offerings],
    ['Tithes', report.finance_tithes],
    ['Thanksgiving', report.finance_thanksgiving],
    ['Seed', report.finance_seed],
    ['Partnership', report.finance_partnership],
    ['First fruits', report.finance_first_fruits],
  ];

  return (
    <div className="h-screen overflow-y-auto bg-slate-50">
      <div className="mx-auto w-full max-w-[1200px] space-y-5 px-4 py-5 sm:px-6 lg:px-7">
        <Link href={`/dashboard/fellowship/${fellowshipId}/cells`}>
          <Button variant="secondary">← Back to Cells</Button>
        </Link>

        {success && <SuccessAlert message={success} onClose={() => setSuccess(null)} />}
        {error && <ErrorAlert message={error} onClose={() => setError(null)} />}

        <div className="flex flex-wrap items-start justify-between gap-4 rounded-lg border border-gray-200 bg-white p-5 shadow-sm">
          <div>
            <h1 className="font-serif text-2xl font-bold text-navy">{report.cell_name}</h1>
            <p className="mt-1 text-slate-500">
              {report.senior_cell_name} · {report.fellowship_name}
            </p>
            <p className="mt-1 text-sm text-slate-600">
              Met {new Date(`${report.meeting_date}T00:00:00`).toLocaleDateString()}
              {report.meeting_type ? ` · ${report.meeting_type}` : ''}
              {report.meeting_week ? ` · ${report.meeting_week}` : ''}
              {report.meeting_duration ? ` · ${report.meeting_duration} min` : ''}
            </p>
          </div>
          <div className="text-right">
            <span className={`rounded-full px-4 py-1 text-sm font-bold ${
              report.status === 'late' ? 'bg-yellow-100 text-yellow-700' : 'bg-green-100 text-green-700'
            }`}>
              {report.status === 'late' ? 'Submitted late' : 'Submitted on time'}
            </span>
            {report.submitted_at && (
              <p className="mt-2 text-xs text-slate-500">{new Date(report.submitted_at).toLocaleString()}</p>
            )}
          </div>
        </div>

        <Section title="Attendance">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Total attendance" value={formatNumber(report.total_attendance)} />
            <Stat label="First timers" value={formatNumber(report.first_timers)} />
            <Stat label="New members" value={formatNumber(report.new_members)} />
            <Stat label="Saved" value={formatNumber(report.number_saved)} />
            <Stat label="Filled with the Holy Ghost" value={formatNumber(report.filled_holy_ghost)} />
            <Stat label="Souls won" value={formatNumber(report.souls_won)} />
            <Stat label="Souls retained" value={formatNumber(report.souls_retained)} />
            <Stat label="On tracker" value={formatNumber(report.souls_on_tracker)} />
          </div>
        </Section>

        <Section title="Finances">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {finances.map(([label, value]) => (
              <Stat key={label} label={label} value={formatMoney(value)} />
            ))}
            <Stat label="Total" value={formatMoney(report.finance_total)} />
          </div>
          {report.finance_collected_by && (
            <p className="mt-3 text-sm text-slate-600">Collected by {report.finance_collected_by}</p>
          )}
        </Section>

        <div className="grid gap-5 lg:grid-cols-2">
          <Section title="Meeting">
            <p className="mb-2 text-sm text-slate-600">
              Bible class teachers: {report.bible_class_teachers.length ? report.bible_class_teachers.join(', ') : '—'}
            </p>
            {report.activities.length > 0 ? (
              <ul className="divide-y divide-gray-100 text-sm">
                {report.activities.map((a, i) => (
                  <li key={i} className="flex justify-between py-1">
                    <span className="text-slate-700">{a.activity_name}{a.handler ? ` · ${a.handler}` : ''}</span>
                    <span className="text-slate-500">{a.duration_minutes} min</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-slate-400">No activities recorded</p>
            )}
          </Section>

          <Section title={`Soul winning (${report.soul_winning_records.length})`}>
            {report.soul_winning_records.length > 0 ? (
              <ul className="divide-y divide-gray-100 text-sm">
                {report.soul_winning_records.map((r, i) => (
                  <li key={i} className="py-1">
                    <span className="font-medium text-slate-800">{r.name}</span>
                    {r.phone && <span className="text-slate-500"> · {r.phone}</span>}
                    {r.is_first_timer && <span className="ml-2 rounded bg-blue-50 px-1 text-xs text-blue-700">First timer</span>}
                    {r.follow_up_date && <span className="block text-xs text-slate-500">Follow up {r.follow_up_date}</span>}
                    {r.response && <span className="block text-xs text-slate-500">{r.response}</span>}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-slate-400">None recorded</p>
            )}
          </Section>

          <Section title="Testimonies"><Text value={report.testimonies} /></Section>
          <Section title="Challenges"><Text value={report.challenges} /></Section>
          <Section title="Monthly plans"><Text value={report.monthly_plans} /></Section>
          <Section title="Other information"><Text value={report.other_info} /></Section>
        </div>

        {report.photo_urls.length > 0 && (
          <Section title="Photos">
            <div className="flex flex-wrap gap-3">
              {report.photo_urls.map((url) => (
                <a key={url} href={url} target="_blank" rel="noopener noreferrer">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={url} alt="Meeting photo" className="h-40 w-auto rounded border border-gray-200 object-cover" />
                </a>
              ))}
            </div>
          </Section>
        )}

        <Section title="Pastor's remarks">
          {canRemark ? (
            <>
              <textarea
                value={remarks}
                onChange={(e) => setRemarks(e.target.value)}
                maxLength={5000}
                rows={4}
                className="w-full rounded border border-gray-300 p-3 text-sm outline-none focus:ring-2 focus:ring-gold"
                placeholder="Add encouragement or follow-up notes for this cell"
              />
              <div className="mt-3 flex justify-end">
                <Button onClick={saveRemarks} loading={saving} disabled={saving || remarks === (report.pastors_remarks ?? '')}>
                  Save remarks
                </Button>
              </div>
            </>
          ) : (
            <Text value={report.pastors_remarks} />
          )}
        </Section>
      </div>
    </div>
  );
}
