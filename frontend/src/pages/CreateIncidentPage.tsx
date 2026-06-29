import { AlertCircle, ArrowLeft, Loader2 } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select } from '@/components/ui/select';
import { Textarea } from '@/components/ui/textarea';
import { useCreateIncident } from '@/hooks/useIncidents';
import type { IncidentSeverity, IncidentStatus } from '@/types';

interface FormState {
  title: string;
  description: string;
  severity: IncidentSeverity;
  status: IncidentStatus;
}

interface FormErrors {
  title?: string;
  severity?: string;
}

function validate(form: FormState): FormErrors {
  const errors: FormErrors = {};
  if (!form.title.trim()) errors.title = 'Title is required';
  else if (form.title.trim().length > 500) errors.title = 'Title must not exceed 500 characters';
  return errors;
}

export function CreateIncidentPage() {
  const navigate = useNavigate();
  const createMutation = useCreateIncident();

  const [form, setForm] = useState<FormState>({
    title: '',
    description: '',
    severity: 'MEDIUM',
    status: 'OPEN',
  });
  const [errors, setErrors] = useState<FormErrors>({});
  const [submitted, setSubmitted] = useState(false);

  function set<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
    if (submitted) setErrors(validate({ ...form, [key]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitted(true);
    const validationErrors = validate(form);
    setErrors(validationErrors);
    if (Object.keys(validationErrors).length > 0) return;

    const incident = await createMutation.mutateAsync({
      title: form.title.trim(),
      description: form.description.trim() || undefined,
      severity: form.severity,
      status: form.status,
    });
    navigate(`/incidents/${incident.id}`);
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      {/* Back link */}
      <Button variant="ghost" size="sm" asChild className="-ml-2">
        <Link to="/incidents">
          <ArrowLeft className="mr-2 h-4 w-4" />
          Back to incidents
        </Link>
      </Button>

      <Card>
        <CardHeader>
          <CardTitle>Create Incident</CardTitle>
          <CardDescription>
            Report a new production incident for investigation and tracking.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} noValidate className="space-y-5">
            {/* API error */}
            {createMutation.isError && (
              <Alert variant="destructive">
                <AlertCircle className="h-4 w-4" />
                <AlertDescription>
                  {createMutation.error instanceof Error
                    ? createMutation.error.message
                    : 'Failed to create incident. Please try again.'}
                </AlertDescription>
              </Alert>
            )}

            {/* Title */}
            <div className="space-y-1.5">
              <Label htmlFor="title">
                Title <span className="text-destructive">*</span>
              </Label>
              <Input
                id="title"
                placeholder="e.g. Payment service outage — elevated error rate"
                value={form.title}
                onChange={(e) => set('title', e.target.value)}
                aria-describedby={errors.title ? 'title-error' : undefined}
                className={errors.title ? 'border-destructive focus-visible:ring-destructive' : ''}
              />
              {errors.title && (
                <p id="title-error" className="text-xs text-destructive">
                  {errors.title}
                </p>
              )}
            </div>

            {/* Description */}
            <div className="space-y-1.5">
              <Label htmlFor="description">Description</Label>
              <Textarea
                id="description"
                placeholder="Describe what is happening, who is affected, and any initial findings…"
                value={form.description}
                onChange={(e) => set('description', e.target.value)}
                className="min-h-[140px]"
              />
            </div>

            {/* Severity + Status row */}
            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <Label htmlFor="severity">
                  Severity <span className="text-destructive">*</span>
                </Label>
                <Select
                  id="severity"
                  value={form.severity}
                  onChange={(e) => set('severity', e.target.value as IncidentSeverity)}
                >
                  <option value="CRITICAL">🔴 Critical</option>
                  <option value="HIGH">🟠 High</option>
                  <option value="MEDIUM">🟡 Medium</option>
                  <option value="LOW">🔵 Low</option>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="status">Initial Status</Label>
                <Select
                  id="status"
                  value={form.status}
                  onChange={(e) => set('status', e.target.value as IncidentStatus)}
                >
                  <option value="OPEN">Open</option>
                  <option value="INVESTIGATING">Investigating</option>
                  <option value="MITIGATED">Mitigated</option>
                  <option value="RESOLVED">Resolved</option>
                  <option value="CLOSED">Closed</option>
                </Select>
              </div>
            </div>

            {/* Actions */}
            <div className="flex justify-end gap-3 pt-2">
              <Button type="button" variant="outline" asChild>
                <Link to="/incidents">Cancel</Link>
              </Button>
              <Button type="submit" disabled={createMutation.isPending}>
                {createMutation.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                {createMutation.isPending ? 'Creating…' : 'Create Incident'}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
