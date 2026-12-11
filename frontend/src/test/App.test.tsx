import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import App from '../App';
import { DataChart } from '../components/DataChart';
import { cleanTextForSpeech } from '../utils/speech';

describe('ZENITH AI Frontend Components', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it('renders AuthScreen when unauthenticated and fills demo credentials', () => {
    render(<App />);
    expect(screen.getByText('ZENITH AI')).toBeInTheDocument();
    expect(screen.getByText('Understand. Plan. Execute. Verify.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Quick Start Demo/i })).toBeInTheDocument();
    const fillBtn = screen.getByRole('button', { name: /Fill Demo Operator/i });
    fireEvent.click(fillBtn);
    const emailInput = screen.getByPlaceholderText('operator@zenith.ai') as HTMLInputElement;
    expect(emailInput.value).toBe('demo@zenith.ai');
    const backendToggle = screen.getByRole('button', { name: /Backend Server URL/i });
    fireEvent.click(backendToggle);
    expect(screen.getByPlaceholderText(/onrender\.com/i)).toBeInTheDocument();
  });

  it('renders simplified chatbox with starter prompts, Add File, and all 10 sections', async () => {
    localStorage.setItem('zenith_token', 'fake-jwt-token');
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url: any) => {
      const path = String(url);
      if (path.includes('/api/auth/me')) {
        return new Response(
          JSON.stringify({ id: 'u1', email: 'demo@zenith.ai', full_name: 'Zenith Operator', role: 'admin' }),
          { status: 200 }
        );
      }
      if (path.includes('/api/conversations')) {
        return new Response(JSON.stringify({ conversations: [] }), { status: 200 });
      }
      if (path.includes('/api/tools')) {
        return new Response(JSON.stringify({ tools: [] }), { status: 200 });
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
            metrics: { total_tasks: 2, uploaded_documents: 1, connected_tools: 6, simulated_tools: 0 },
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Tool Connections/i })).toBeInTheDocument();
    });

    expect(screen.getByText(/What would you like ZENITH AI to do/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Add File/i })).toBeInTheDocument();
    expect(screen.getByText(/Content Creator \(Flow \+ YouTube\)/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Content Studio/i })).toBeInTheDocument();

    const expectedSections = [
      'Main AI Chat',
      'Agent Activity',
      'Task Planner',
      'Tool Connections',
      'Memory Manager',
      'Knowledge Base',
      'Execution History',
      'Model Settings',
      'Permissions & Security',
      'System Health',
    ];
    for (const label of expectedSections) {
      expect(screen.getByRole('button', { name: new RegExp(label, 'i') })).toBeInTheDocument();
    }

    // Switch theme dark -> light
    const themeBtn = screen.getByRole('button', { name: /Light/i });
    fireEvent.click(themeBtn);
    expect(document.documentElement.classList.contains('dark')).toBe(false);

    // Navigate to System Health
    fireEvent.click(screen.getByRole('button', { name: /System Health/i }));
    await waitFor(() => {
      expect(screen.getByText(/zenith-deterministic-v1/i)).toBeInTheDocument();
    });
  });

  it('renders Workflow Builder with searchable palette, AI generator, and node inspector', async () => {
    localStorage.setItem('zenith_token', 'fake-jwt-token');
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url: any) => {
      const path = String(url);
      if (path.includes('/api/auth/me')) {
        return new Response(
          JSON.stringify({ id: 'u1', email: 'demo@zenith.ai', full_name: 'Zenith Operator', role: 'admin' }),
          { status: 200 }
        );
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
                id: 'tpl_morning_research',
                name: 'Morning AI Research Briefing',
                description: 'Research briefing',
                trigger_type: 'schedule',
                nodes: [],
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
      return new Response(JSON.stringify({}), { status: 200 });
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Workflow Builder/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Workflow Builder/i }));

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
