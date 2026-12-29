import { describe, it, expect, vi, beforeEach } from 'vitest'
import axios from 'axios'
import { api } from '../api'
import type { Lead, LeadPayload } from '../../types/lead'

// Mock axios
vi.mock('axios')

const mockAxios = vi.mocked(axios)

describe('API Service', () => {
  const mockLead: Lead = {
    id: 'LEAD_1',
    lead_id: 'LEAD_1',
    name: 'John Doe',
    email: 'john@example.com',
    phone: '+15551234567',
    property_type: 'residential',
    location: 'New York, NY',
    estimated_value: 500000,
    selling_timeline: 'within_3_months',
    motivation: 'Relocating',
    status: 'new',
    source: 'website_form',
    seller_intent: 'unknown',
    lead_score: 0,
    created_at: '2024-01-15T10:00:00Z',
    updated_at: '2024-01-15T10:00:00Z',
  }

  const mockLeadPayload: LeadPayload = {
    name: 'John Doe',
    email: 'john@example.com',
    phone: '+15551234567',
    property_type: 'residential',
    location: 'New York, NY',
    estimated_value: 500000,
    selling_timeline: 'within_3_months',
    motivation: 'Relocating',
  }

  beforeEach(() => {
    vi.clearAllMocks()
  })

  describe('createLead', () => {
    it('should create a lead successfully', async () => {
      const mockResponse = {
        data: {
          success: true,
          message: 'Lead registered successfully',
          lead_id: 'LEAD_NEW123',
        },
      }
      mockAxios.create.mockReturnValue({
        post: vi.fn().mockResolvedValue(mockResponse),
      } as any)

      const result = await api.createLead(mockLeadPayload)

      expect(result.success).toBe(true)
      expect(result.lead_id).toBe('LEAD_NEW123')
      expect(result.message).toBe('Lead registered successfully')
    })

    it('should handle API errors', async () => {
      mockAxios.create.mockReturnValue({
        post: vi.fn().mockRejectedValue(new Error('Network error')),
      } as any)

      await expect(api.createLead(mockLeadPayload)).rejects.toThrow('Network error')
    })
  })

  describe('getLeads', () => {
    it('should fetch and normalize leads', async () => {
      const mockResponse = {
        data: [
          { ...mockLead, id: 'LEAD_1' },
          { ...mockLead, id: 'LEAD_2', lead_id: 'LEAD_2', name: 'Jane Smith' },
        ],
      }
      mockAxios.create.mockReturnValue({
        get: vi.fn().mockResolvedValue(mockResponse),
      } as any)

      const leads = await api.getLeads()

      expect(leads).toHaveLength(2)
      expect(leads[0].id).toBe('LEAD_1')
      expect(leads[1].id).toBe('LEAD_2')
    })

    it('should handle missing id and lead_id', async () => {
      const mockResponse = {
        data: [
          { ...mockLead, id: undefined, lead_id: undefined, name: 'No ID Lead' },
        ],
      }
      mockAxios.create.mockReturnValue({
        get: vi.fn().mockResolvedValue(mockResponse),
      } as any)

      const leads = await api.getLeads()

      expect(leads).toHaveLength(1)
      expect(leads[0].id).toBe('')
    })
  })

  describe('getLead', () => {
    it('should fetch a single lead', async () => {
      const mockResponse = { data: mockLead }
      mockAxios.create.mockReturnValue({
        get: vi.fn().mockResolvedValue(mockResponse),
      } as any)

      const lead = await api.getLead('LEAD_1')

      expect(lead.id).toBe('LEAD_1')
      expect(lead.name).toBe('John Doe')
    })
  })

  describe('updateLeadStatus', () => {
    it('should update lead status', async () => {
      const mockResponse = {
        data: {
          success: true,
          lead: { ...mockLead, status: 'contacted' },
        },
      }
      mockAxios.create.mockReturnValue({
        patch: vi.fn().mockResolvedValue(mockResponse),
      } as any)

      const result = await api.updateLeadStatus('LEAD_1', 'contacted')

      expect(result.success).toBe(true)
      expect(result.lead.status).toBe('contacted')
    })
  })

  describe('getHealth', () => {
    it('should fetch health status', async () => {
      const mockResponse = { data: { status: 'healthy' } }
      mockAxios.create.mockReturnValue({
        get: vi.fn().mockResolvedValue(mockResponse),
      } as any)

      const health = await api.getHealth()

      expect(health.status).toBe('healthy')
    })
  })
})