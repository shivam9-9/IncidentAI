import { useParams, Link } from 'react-router-dom';
import { format, formatDistanceToNow } from 'date-fns';
import {
  AlertTriangle, ArrowLeft, Bot, Calendar, Clock,
  Edit2, RefreshCw, Search, Tag,
} from 'lucide-react';

import { SeverityBadge, StatusBadge } from '@/components/incidents/IncidentBadges';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { useIncidentDetail } from '@/hooks/useIncidents';

export function IncidentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { data: incident, isLoading, refetch } = useIncidentDetail(id!);

  if (isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-48" />
        <Skeleton className="h-48 w-full rounded-lg" />
        <div className="grid gap-4 md:grid-cols-2">
          <Skeleton className="h-32 rounded-lg" />
          <Skeleton className="h-32 rounded-lg" />
        </div>
      </div>
    );
  }

  if (!incident) {
    return (
      <div className="flex flex-col items-center justify-center py-16 text-center gap-3">
        <AlertTriangle className="h-10 w-10 text-muted-foreground" />
        <p className="font-medium text-lg">Incident not found</p>
        <p className="text-muted-foreground text-sm">The incident with ID "{id}" doesn't exist.</p>
        <Button asChild variant="outline">
          <Link to="/incidents">
            <ArrowLeft className="mr-2 h-4 w-4" />
            Back to incidents
          </Link>
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Breadcrumb row */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <Button variant="ghost" size="sm" asChild className="gap-1.5 -ml-1">
          <Link to="/incidents">
            <ArrowLeft className="h-4 w-4" />
            Incidents
          </Link>
        </Button>
        <div className="flex gap-2">
          <Button variant="ghost" size="icon" onClick={() => refetch()} className="h-9 w-9">
            <RefreshCw className="h-4 w-4" />
          </Button>
          <Button variant="outline" size="sm" className="gap-1.5">
            <Edit2 className="h-4 w-4" />
            Edit
          </Button>
          <Button size="sm" asChild className="gap-1.5">
            <Link to="/investigations">
              <Bot className="h-4 w-4" />
              Start Investigation
            </Link>
          </Button>
        </div>
      </div>

      {/* Header */}
      <Card>
        <CardContent className="pt-5">
          <div className="flex items-start justify-between gap-4 flex-wrap">
            <div className="flex-1 min-w-0">
              <h1 className="text-xl font-bold leading-snug mb-2">{incident.title}</h1>
              <div className="flex flex-wrap items-center gap-2 mb-3">
                <SeverityBadge severity={incident.severity} />
                <StatusBadge status={incident.status} />
                {incident.tags?.map((tag) => (
                  <span key={tag} className="inline-flex items-center gap-1 rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">
                    <Tag className="h-3 w-3" />
                    {tag}
                  </span>
                ))}
              </div>
              {incident.description && (
                <p className="text-sm text-muted-foreground leading-relaxed">{incident.description}</p>
              )}
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Metadata grid */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Card>
          <CardContent className="pt-4 flex items-start gap-3">
            <div className="rounded-full bg-muted p-2">
              <Calendar className="h-4 w-4 text-muted-foreground" />
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Created</p>
              <p className="text-sm font-medium">{format(new Date(incident.createdAt), 'MMM d, yyyy')}</p>
              <p className="text-xs text-muted-foreground">{formatDistanceToNow(new Date(incident.createdAt), { addSuffix: true })}</p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-4 flex items-start gap-3">
            <div className="rounded-full bg-muted p-2">
              <Clock className="h-4 w-4 text-muted-foreground" />
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Last Updated</p>
              <p className="text-sm font-medium">{format(new Date(incident.updatedAt), 'MMM d, yyyy')}</p>
              <p className="text-xs text-muted-foreground">{formatDistanceToNow(new Date(incident.updatedAt), { addSuffix: true })}</p>
            </div>
          </CardContent>
        </Card>

        {incident.assignedTo && (
          <Card>
            <CardContent className="pt-4 flex items-start gap-3">
              <div className="rounded-full bg-muted p-2">
                <Search className="h-4 w-4 text-muted-foreground" />
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Assigned To</p>
                <p className="text-sm font-medium">{incident.assignedTo}</p>
              </div>
            </CardContent>
          </Card>
        )}
      </div>

      {/* Start investigation CTA */}
      <Card className="border-primary/20 bg-primary/5">
        <CardContent className="pt-4 flex items-center justify-between flex-wrap gap-3">
          <div>
            <p className="font-medium text-sm">Run AI Investigation</p>
            <p className="text-xs text-muted-foreground mt-0.5">
              Let the multi-agent pipeline analyze logs, metrics, and database state to find the root cause.
            </p>
          </div>
          <Button asChild>
            <Link to="/investigations">
              <Bot className="mr-2 h-4 w-4" />
              Start Investigation
            </Link>
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
