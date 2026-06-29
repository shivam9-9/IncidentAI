import { useState } from 'react';
import {
  Bell, CheckCircle2, Mail, Moon, Palette,
  Save, Slack, Sun, Monitor, Shield, Users,
} from 'lucide-react';

import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Separator } from '@/components/ui/separator';
import { useTheme } from '@/components/theme-provider';
import { cn } from '@/lib/utils';

// ── Appearance ────────────────────────────────────────────────────────────────

function AppearanceSection() {
  const { theme, setTheme } = useTheme();
  const themes = [
    { value: 'light' as const, icon: Sun,     label: 'Light' },
    { value: 'dark'  as const, icon: Moon,    label: 'Dark' },
    { value: 'system'as const, icon: Monitor, label: 'System' },
  ];
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base flex items-center gap-2">
          <Palette className="h-4 w-4" />
          Appearance
        </CardTitle>
        <CardDescription>Customize the look and feel of IncidentAI</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div>
          <Label className="text-xs text-muted-foreground uppercase tracking-wide mb-2 block">Theme</Label>
          <div className="flex gap-2">
            {themes.map(({ value, icon: Icon, label }) => (
              <button
                key={value}
                onClick={() => setTheme(value)}
                className={cn(
                  'flex flex-col items-center gap-1.5 rounded-lg border p-3 flex-1 transition-all',
                  theme === value
                    ? 'border-primary bg-primary/5 text-primary'
                    : 'border-border text-muted-foreground hover:border-muted-foreground/40',
                )}
              >
                <Icon className="h-4 w-4" />
                <span className="text-xs font-medium">{label}</span>
              </button>
            ))}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

// ── Notifications ─────────────────────────────────────────────────────────────

function NotificationsSection() {
  const [prefs, setPrefs] = useState({
    email: true, slack: false, inApp: true,
    critical: true, high: true, medium: false, low: false,
    investigationStart: false, investigationComplete: true, approvalRequired: true,
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base flex items-center gap-2">
          <Bell className="h-4 w-4" />
          Notifications
        </CardTitle>
        <CardDescription>Choose when and how you receive alerts</CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground mb-3">Channels</p>
          <div className="space-y-3">
            {[
              { key: 'email', label: 'Email alerts', desc: 'Receive alerts via email' },
              { key: 'slack', label: 'Slack notifications', desc: 'Push to your Slack channel' },
              { key: 'inApp', label: 'In-app notifications', desc: 'Bell icon in the header' },
            ].map(({ key, label, desc }) => (
              <div key={key} className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium">{label}</p>
                  <p className="text-xs text-muted-foreground">{desc}</p>
                </div>
                <Switch
                  checked={prefs[key as keyof typeof prefs] as boolean}
                  onCheckedChange={(v) => setPrefs((p) => ({ ...p, [key]: v }))}
                />
              </div>
            ))}
          </div>
        </div>

        <Separator />

        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground mb-3">Severity Thresholds</p>
          <div className="grid grid-cols-2 gap-3">
            {[
              { key: 'critical', label: 'Critical', color: 'text-red-400' },
              { key: 'high',     label: 'High',     color: 'text-orange-400' },
              { key: 'medium',   label: 'Medium',   color: 'text-amber-400' },
              { key: 'low',      label: 'Low',      color: 'text-blue-400' },
            ].map(({ key, label, color }) => (
              <div key={key} className="flex items-center justify-between rounded-lg border border-border p-2.5">
                <span className={cn('text-sm font-medium', color)}>{label}</span>
                <Switch
                  checked={prefs[key as keyof typeof prefs] as boolean}
                  onCheckedChange={(v) => setPrefs((p) => ({ ...p, [key]: v }))}
                />
              </div>
            ))}
          </div>
        </div>

        <Separator />

        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground mb-3">Event Triggers</p>
          <div className="space-y-3">
            {[
              { key: 'investigationStart', label: 'Investigation started' },
              { key: 'investigationComplete', label: 'Investigation completed' },
              { key: 'approvalRequired', label: 'Human approval required' },
            ].map(({ key, label }) => (
              <div key={key} className="flex items-center justify-between">
                <p className="text-sm">{label}</p>
                <Switch
                  checked={prefs[key as keyof typeof prefs] as boolean}
                  onCheckedChange={(v) => setPrefs((p) => ({ ...p, [key]: v }))}
                />
              </div>
            ))}
          </div>
        </div>

        <Button size="sm" className="gap-2">
          <Save className="h-4 w-4" />
          Save Preferences
        </Button>
      </CardContent>
    </Card>
  );
}

// ── Slack ─────────────────────────────────────────────────────────────────────

function SlackSection() {
  const [config, setConfig] = useState({ webhookUrl: '', channel: '#incidents', enabled: false });
  const [saved, setSaved] = useState(false);

  function save() {
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base flex items-center gap-2">
          <Slack className="h-4 w-4" />
          Slack Integration
        </CardTitle>
        <CardDescription>Send incident alerts to a Slack channel via webhook</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <p className="text-sm font-medium">Enable Slack Alerts</p>
            <p className="text-xs text-muted-foreground">Post alerts to your Slack workspace</p>
          </div>
          <Switch checked={config.enabled} onCheckedChange={(v) => setConfig((c) => ({ ...c, enabled: v }))} />
        </div>
        <Separator />
        <div className="space-y-3">
          <div>
            <Label htmlFor="webhook" className="text-xs text-muted-foreground mb-1.5 block">Webhook URL</Label>
            <Input
              id="webhook"
              placeholder="https://hooks.slack.com/services/..."
              value={config.webhookUrl}
              onChange={(e) => setConfig((c) => ({ ...c, webhookUrl: e.target.value }))}
            />
          </div>
          <div>
            <Label htmlFor="channel" className="text-xs text-muted-foreground mb-1.5 block">Default Channel</Label>
            <Input
              id="channel"
              placeholder="#incidents"
              value={config.channel}
              onChange={(e) => setConfig((c) => ({ ...c, channel: e.target.value }))}
            />
          </div>
        </div>
        <div className="flex gap-2">
          <Button size="sm" onClick={save} className="gap-2">
            {saved ? <CheckCircle2 className="h-4 w-4 text-emerald-400" /> : <Save className="h-4 w-4" />}
            {saved ? 'Saved!' : 'Save'}
          </Button>
          <Button size="sm" variant="outline" disabled={!config.webhookUrl}>
            Send Test
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

// ── Email ─────────────────────────────────────────────────────────────────────

function EmailSection() {
  const [config, setConfig] = useState({
    enabled: true, fromAddress: 'alerts@incidentai.io', recipients: '', includeRca: true,
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base flex items-center gap-2">
          <Mail className="h-4 w-4" />
          Email Alerts
        </CardTitle>
        <CardDescription>Configure email notifications for your team</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex items-center justify-between">
          <p className="text-sm font-medium">Enable Email Alerts</p>
          <Switch checked={config.enabled} onCheckedChange={(v) => setConfig((c) => ({ ...c, enabled: v }))} />
        </div>
        <Separator />
        <div className="space-y-3">
          <div>
            <Label className="text-xs text-muted-foreground mb-1.5 block">From Address</Label>
            <Input value={config.fromAddress} onChange={(e) => setConfig((c) => ({ ...c, fromAddress: e.target.value }))} />
          </div>
          <div>
            <Label className="text-xs text-muted-foreground mb-1.5 block">Recipients (comma separated)</Label>
            <Input placeholder="oncall@company.com, sre@company.com" value={config.recipients} onChange={(e) => setConfig((c) => ({ ...c, recipients: e.target.value }))} />
          </div>
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm">Include RCA in emails</p>
              <p className="text-xs text-muted-foreground">Attach root cause analysis to alert emails</p>
            </div>
            <Switch checked={config.includeRca} onCheckedChange={(v) => setConfig((c) => ({ ...c, includeRca: v }))} />
          </div>
        </div>
        <Button size="sm" className="gap-2"><Save className="h-4 w-4" />Save Configuration</Button>
      </CardContent>
    </Card>
  );
}

// ── RBAC ──────────────────────────────────────────────────────────────────────

function RbacSection() {
  const ROLES = [
    { role: 'TENANT_ADMIN', desc: 'Full admin access — manage users, integrations, settings', badge: 'text-red-400 border-red-400/30' },
    { role: 'INCIDENT_MANAGER', desc: 'Create and manage incidents, trigger investigations', badge: 'text-orange-400 border-orange-400/30' },
    { role: 'INVESTIGATOR', desc: 'Run investigations and view all results', badge: 'text-blue-400 border-blue-400/30' },
    { role: 'APPROVER', desc: 'Review and approve/reject RCA reports', badge: 'text-violet-400 border-violet-400/30' },
    { role: 'VIEWER', desc: 'Read-only access to incidents, investigations, and reports', badge: 'text-muted-foreground border-border' },
  ];

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base flex items-center gap-2">
          <Shield className="h-4 w-4" />
          Role-Based Access Control
        </CardTitle>
        <CardDescription>Manage user permissions within this tenant</CardDescription>
      </CardHeader>
      <CardContent>
        <div className="space-y-2">
          {ROLES.map(({ role, desc, badge }) => (
            <div key={role} className="flex items-start gap-3 rounded-lg border border-border p-3">
              <span className={cn('text-[10px] font-semibold border rounded-full px-2 py-0.5 mt-0.5 shrink-0', badge)}>
                {role.replace(/_/g, ' ')}
              </span>
              <p className="text-sm text-muted-foreground">{desc}</p>
            </div>
          ))}
        </div>
        <Button size="sm" className="mt-4 gap-2" variant="outline">
          <Users className="h-4 w-4" />
          Manage User Roles
        </Button>
      </CardContent>
    </Card>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export function SettingsPage() {
  return (
    <div className="space-y-4 max-w-3xl">
      <div>
        <h2 className="text-xl font-bold">Settings</h2>
        <p className="text-sm text-muted-foreground mt-0.5">Configure your workspace preferences</p>
      </div>

      <Tabs defaultValue="appearance">
        <TabsList>
          <TabsTrigger value="appearance"><Palette className="mr-1.5 h-3.5 w-3.5" />Appearance</TabsTrigger>
          <TabsTrigger value="notifications"><Bell className="mr-1.5 h-3.5 w-3.5" />Notifications</TabsTrigger>
          <TabsTrigger value="integrations"><Slack className="mr-1.5 h-3.5 w-3.5" />Integrations</TabsTrigger>
          <TabsTrigger value="rbac"><Shield className="mr-1.5 h-3.5 w-3.5" />Access</TabsTrigger>
        </TabsList>

        <TabsContent value="appearance" className="space-y-4"><AppearanceSection /></TabsContent>
        <TabsContent value="notifications" className="space-y-4"><NotificationsSection /></TabsContent>
        <TabsContent value="integrations" className="space-y-4">
          <SlackSection />
          <EmailSection />
        </TabsContent>
        <TabsContent value="rbac" className="space-y-4"><RbacSection /></TabsContent>
      </Tabs>
    </div>
  );
}
