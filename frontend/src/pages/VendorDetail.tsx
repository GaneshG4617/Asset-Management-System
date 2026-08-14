import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api } from '../api/client';
import PageHeader from '../components/PageHeader';
import StatusBadge from '../components/StatusBadge';
import type { VendorDetail as VendorDetailType } from '../types';

export default function VendorDetail() {
  const { id } = useParams();
  const [vendor, setVendor] = useState<VendorDetailType | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api<VendorDetailType>(`/api/vendors/${id}`)
      .then(setVendor)
      .catch((e) => setError(e.message));
  }, [id]);

  if (error) return <div className="alert error">{error}</div>;
  if (!vendor) return <p className="muted">Loading…</p>;

  return (
    <div>
      <PageHeader
        title={vendor.name}
        subtitle={vendor.vendor_code}
        actions={
          <Link className="btn" to="/vendors">
            Back
          </Link>
        }
      />
      <div className="two-col">
        <section className="panel">
          <h2>Contact</h2>
          <dl className="detail-list">
            <div>
              <dt>Contact person</dt>
              <dd>{vendor.contact_person || '—'}</dd>
            </div>
            <div>
              <dt>Email</dt>
              <dd>{vendor.email || '—'}</dd>
            </div>
            <div>
              <dt>Phone</dt>
              <dd>{vendor.phone || '—'}</dd>
            </div>
            <div>
              <dt>Address</dt>
              <dd>{vendor.address || '—'}</dd>
            </div>
            <div>
              <dt>GST</dt>
              <dd>{vendor.gst_number || '—'}</dd>
            </div>
            <div>
              <dt>Status</dt>
              <dd>
                <StatusBadge status={vendor.status} />
              </dd>
            </div>
          </dl>
        </section>
        <section className="panel">
          <h2>Supplied assets</h2>
          {vendor.assets.length === 0 ? (
            <p className="muted">No assets from this vendor.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Asset</th>
                  <th>Model</th>
                  <th>Purchase</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {vendor.assets.map((a) => (
                  <tr key={a.asset_id}>
                    <td>
                      <Link to={`/assets/${a.asset_id}`}>{a.asset_code}</Link>
                    </td>
                    <td>
                      {a.brand} {a.model}
                    </td>
                    <td>{a.purchase_date || '—'}</td>
                    <td>
                      <StatusBadge status={a.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>
    </div>
  );
}
