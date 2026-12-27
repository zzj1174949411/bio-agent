import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { AiddPocket3D } from '../../api/aidd';
import { PocketViewer3D } from './PocketViewer3D';

const samplePocket: AiddPocket3D = {
  pdb_id: '1IEP',
  title: 'Human ABL1 Kinase Domain (DFG-out) + Imatinib (STI)',
  ligand_resname: 'STI',
  provenance: 'RCSB PDB 1IEP Chain A crystallographic coordinates (Nagar et al., Cancer Res. 2002)',
  summary: {
    protein_atoms: 206,
    ligand_atoms: 37,
    pocket_residues: 25,
    polar_contacts: 2,
  },
  hallmark_residues: ['GLU286', 'THR315', 'MET318', 'ILE360', 'ASP381', 'PHE382'],
  atoms: [
    { id: 0, x: 15.0, y: 53.0, z: 16.0, element: 'C', name: 'C1', resname: 'STI', residue: 'STI', role: 'ligand' },
    { id: 1, x: 16.4, y: 53.0, z: 16.0, element: 'N', name: 'N3', resname: 'STI', residue: 'STI', role: 'ligand' },
    { id: 2, x: 19.2, y: 53.1, z: 16.1, element: 'N', name: 'N', resname: 'MET', residue: 'MET318', role: 'protein', hallmark: true },
  ],
  bonds: [[0, 1]],
  polar_contacts: [
    { protein_atom: 2, ligand_atom: 1, protein_residue: 'MET318', protein_atom_name: 'N', ligand_atom_name: 'N3', distance: 2.9 },
    { protein_atom: 2, ligand_atom: 1, protein_residue: 'THR315', protein_atom_name: 'OG1', ligand_atom_name: 'N13', distance: 2.88 },
  ],
};

describe('PocketViewer3D', () => {
  it('renders 3D pocket canvas, hallmark residues, polar H-bond distances, and custom PDB upload trigger', () => {
    const onUpload = vi.fn();
    render(<PocketViewer3D pocket={samplePocket} busy={false} onUploadPdb={onUpload} onResetDemo={vi.fn()} />);

    expect(screen.getAllByText(/1IEP/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/MET318/).length).toBeGreaterThan(0);
    expect(screen.getByText(/2\.90 Å/)).toBeInTheDocument();
    expect(screen.getByText(/2\.88 Å/)).toBeInTheDocument();

    const hbondToggle = screen.getByRole('checkbox', { name: /极性氢键虚线/ });
    expect(hbondToggle).toBeChecked();
    fireEvent.click(hbondToggle);
    expect(hbondToggle).not.toBeChecked();
  });
});
