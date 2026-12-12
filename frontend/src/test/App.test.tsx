import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import App from '../App';
import { DataChart } from '../components/DataChart';
import { cleanTextForSpeech } from '../utils/speech';

function mockFetchHandlers() {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (url: any) => {
    const path = String(url);
    if (path.includes('/api/auth/me')) {
      return new Response(
        JSON.stringify({ id: 'u1', email: 'demo@zenith.ai', full_name: 'Zenith Operator', role: 'admin' }),
        { status: 200 }
      );
    }
    if (path.includes('/api/analytics/overview')) {
      return new Response(
        JSON.stringify({
          kpis: {
            total_workflows: 4,
            active_workflows: 3,
            total_workflow_runs: 6,
            workflow_success_count: 5,
            workflow_failed_count: 1,
            avg_workflow_duration_ms: 420,
            total_tasks: 7,
            task_success_count: 6,
            task_failed_count: 1,
            avg_task_duration_ms: 210,
            successful_executions: 11,
            failed_executions: 2,
            registered_agents: 12,
            active_agents: 4,
            connected_integrations: 2,
            simulated_integrations: 3,
            uploaded_documents: 3,
            memory_records: 5,
            productivity_items: 2,
          },
          agent_usage: [{ agent: 'ResearchAgent', executions: 4 }],
          workflow_performance: [],
          recent_errors: [],
          charts: {
            agent_usage_chart: {
              type: 'bar',
              title: 'Most Frequently Executed Agents',
              labels: ['ResearchAgent'],
              series_name: 'Step Runs',
              values: [4],
            },
          },
        }),
        { status: 200 }
      );
    }
    if (path.includes('/api/security/overview')) {
      return new Response(
        JSON.stringify({
          rbac_role: 'admin',
          user_email: 'demo@zenith.ai',
          rate_limit_per_minute: 90,
          encrypted_provider_keys: 1,
          encrypted_oauth_tokens: 0,
          injection_alerts_total: 0,
          flagged_documents: [],
          pending_approvals_count: 0,
          policies: [],
          audit_events: [],
        }),
        { status: 200 }
      );
    }
    if (path.includes('/api/executions')) {
      return new Response(JSON.stringify({ logs: [] }), { status: 200 });
    }
    if (path.includes('/api/permissions')) {
      return new Response(JSON.stringify({ policies: [], approvals: [] }), { status: 200 });
    }
    if (path.includes('/api/conversations')) {
      return new Response(JSON.stringify({ conversations: [] }), { status: 200 });
    }
    if (path.includes('/api/workflows/catalog')) {
      return new Response(
        JSON.stringify({
          node_palette: [
            { category: 'trigger', node_type: 'manual_trigger', label: 'Manual Trigger', description: 'Start', permission_level: 'READ' },
            { category: 'data', node_type: 'tool_action', tool_id: 'web_research', label: 'Web Research', description: 'Search', permission_level: 'READ' },
            { category: 'logic', node_type: 'condition', label: 'If / Else Condition', description: 'Branch', permission_level: 'READ' },
          ],
          templates: [
            {
              id: 'tpl_smart_research',
              name: 'Smart Research Pipeline',
              category: 'research',
              description: 'Automated multi-source research',
              trigger_type: 'manual',
              agents: ['ResearchAgent', 'VerificationAgent'],
              input_requirements: ['topic'],
              expected_output: 'Verified Markdown Report',
              permissions: ['READ'],
              nodes: [{ id: 's1' }],
              edges: [],
            },
          ],
        }),
        { status: 200 }
      );
    }
    if (path.includes('/api/workflows')) {
      return new Response(JSON.stringify({ workflows: [] }), { status: 200 });
    }
    if (path.includes('/api/tools')) {
      return new Response(JSON.stringify({ tools: [] }), { status: 200 });
    }
    if (path.includes('/api/models')) {
      return new Response(JSON.stringify({ models: [] }), { status: 200 });
    }
    if (path.includes('/api/files')) {
      return new Response(JSON.stringify({ files: [] }), { status: 200 });
    }
    if (path.includes('/api/system/health')) {
      return new Response(
        JSON.stringify({
          status: 'healthy',
          app_name: 'ZENITH AI',
          tagline: 'Understand. Plan. Execute. Verify.',
          version: '1.0.0',
          environment: 'test',
          database: { connected: true, dialect: 'sqlite' },
          active_model: { provider: 'local', model_name: 'zenith-deterministic-v1', has_api_key: false },
          metrics: { total_tasks: 7, uploaded_documents: 3, connected_tools: 2, simulated_tools: 3 },
        }),
        { status: 200 }
      );
    }
    return new Response(JSON.stringify({}), { status: 200 });
  });
}

describe('ZENITH AI Upgraded Platform UI', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it('renders AuthScreen when unauthenticated and fills demo credentials', () => {
    render(<App />);
    expect(screen.getByText('ZENITH AI')).toBeInTheDocument();
    expect(screen.getByText('Understand. Plan. Execute. Verify.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Quick Start Demo/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Fill Demo Operator/i }));
    const emailInput = screen.getByPlaceholderText('operator@zenith.ai') as HTMLInputElement;
    expect(emailInput.value).toBe('demo@zenith.ai');
    fireEvent.click(screen.getByRole('button', { name: /Backend Server URL/i }));
    expect(screen.getByPlaceholderText(/onrender\.com/i)).toBeInTheDocument();
  });

  it('renders all 16 navigation sections, Overview KPIs, Marketplace, Analytics, and Settings', async () => {
    localStorage.setItem('zenith_token', 'fake-jwt-token');
    mockFetchHandlers();

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Workflow Marketplace/i })).toBeInTheDocument();
    });

    const expected16Sections = [
      'Overview',
      'AI Command Center',
      'AI Agents',
      'Workflow Studio',
      'Workflow Marketplace',
      'Research Intelligence',
      'Data Lab',
      'Document Intelligence',
      'Developer Studio',
      'Productivity Hub',
      'Knowledge Memory',
      'Integrations',
      'Execution History',
      'Analytics',
      'Security Center',
      'Settings',
    ];
    for (const label of expected16Sections) {
      expect(screen.getAllByRole('button', { name: new RegExp(`^${label}$`, 'i') }).length).toBeGreaterThan(0);
    }

    // Overview KPI values load from analytics
    await waitFor(() => {
      expect(screen.getByText(/Agents Registered: 12/i)).toBeInTheDocument();
    });

    // Navigate to AI Command Center
    fireEvent.click(screen.getAllByRole('button', { name: /^AI Command Center$/i })[0]);
    await waitFor(() => {
      expect(screen.getByText(/What would you like ZENITH AI to do/i)).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /Add File/i })).toBeInTheDocument();
    });

    // Navigate to Workflow Marketplace
    fireEvent.click(screen.getAllByRole('button', { name: /^Workflow Marketplace$/i })[0]);
    await waitFor(() => {
      expect(screen.getByText('Smart Research Pipeline')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /Clone & Open/i })).toBeInTheDocument();
    });

    // Navigate to Security Center
    fireEvent.click(screen.getAllByRole('button', { name: /^Security Center$/i })[0]);
    await waitFor(() => {
      expect(screen.getByText(/ZENITH Guard Security Telemetry/i)).toBeInTheDocument();
    });

    // Switch theme dark -> light & open Settings
    fireEvent.click(screen.getAllByRole('button', { name: /Light/i })[0]);
    expect(document.documentElement.classList.contains('dark')).toBe(false);

    fireEvent.click(screen.getAllByRole('button', { name: /^Settings$/i })[0]);
    await waitFor(() => {
      expect(screen.getByText(/zenith-deterministic-v1/i)).toBeInTheDocument();
    });
  });

  it('renders Workflow Studio with searchable palette, AI generator, and node inspector', async () => {
    localStorage.setItem('zenith_token', 'fake-jwt-token');
    mockFetchHandlers();

    render(<App />);

    await waitFor(() => {
      expect(screen.getAllByRole('button', { name: /^Workflow Studio$/i }).length).toBeGreaterThan(0);
    });

    fireEvent.click(screen.getAllByRole('button', { name: /^Workflow Studio$/i })[0]);

    await waitFor(() => {
      expect(screen.getByPlaceholderText('Search nodes & tools...')).toBeInTheDocument();
    });
    expect(screen.getByRole('button', { name: /Generate Graph/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Run Workflow/i })).toBeInTheDocument();
    expect(screen.getByText('Node Inspector')).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('Web Research')).toBeInTheDocument();
    });
  });

  it('renders DataChart bars accurately and cleans text for speech', () => {
    render(
      <DataChart
        chart={{
          type: 'bar',
          title: 'Revenue Growth',
          labels: ['Jan', 'Feb'],
          series_name: 'revenue',
          values: [100, 200],
        }}
      />
    );
    expect(screen.getByText('Revenue Growth')).toBeInTheDocument();
    expect(screen.getByText('200')).toBeInTheDocument();
    expect(cleanTextForSpeech('### Hello **world** https://example.org')).toBe('Hello world link');
  });
});
