import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { Badge } from '../Badge';

describe('Badge', () => {
  it('renders the PASS variant with success styling', () => {
    render(<Badge variant="pass">PASS</Badge>);
    expect(screen.getByText('PASS').className).toContain('text-pass');
    expect(screen.getByText('PASS').className).toContain('border-pass');
  });

  it('renders the FAIL variant with danger styling', () => {
    render(<Badge variant="fail">FAIL</Badge>);
    expect(screen.getByText('FAIL').className).toContain('text-fail');
  });

  it('renders the demo variant with warn styling (honest demo labeling)', () => {
    render(<Badge variant="demo">Demo CV</Badge>);
    expect(screen.getByText('Demo CV').className).toContain('text-warn');
  });

  it('defaults to the neutral variant', () => {
    render(<Badge>plain</Badge>);
    expect(screen.getByText('plain').className).toContain('text-dim');
  });

  it('supports mono + custom className passthrough', () => {
    render(
      <Badge variant="accent" mono className="extra">
        12.3 ms
      </Badge>,
    );
    const el = screen.getByText('12.3 ms');
    expect(el.className).toContain('font-mono');
    expect(el.className).toContain('extra');
  });
});
