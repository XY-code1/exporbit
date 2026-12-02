import {useCallback, useEffect, useRef, useState} from 'react'
import {productApi} from './api/products'

const EMPTY = {items: [], loading: false, error: ''}

/** 企业产品档案：询盘匹配与回复生成的企业侧依据。 */
export function useProducts() {
  const [state, setState] = useState(EMPTY)
  const version = useRef(0)

  const reload = useCallback(async () => {
    const token = ++version.current
    setState(previous => ({...previous, loading: true, error: ''}))
    try {
      const data = await productApi.list()
      if (version.current !== token) return
      setState({items: data.items || [], loading: false, error: ''})
    } catch (error) {
      if (version.current === token) setState({items: [], loading: false, error: error.message})
    }
  }, [])

  useEffect(() => {
    reload()
    return () => { version.current += 1 }
  }, [reload])

  const create = useCallback(async payload => {
    await productApi.create(payload)
    await reload()
  }, [reload])

  const update = useCallback(async (id, payload) => {
    await productApi.update(id, payload)
    await reload()
  }, [reload])

  const remove = useCallback(async id => {
    await productApi.remove(id)
    await reload()
  }, [reload])

  const importCsv = useCallback(async csv => {
    const result = await productApi.importCsv(csv)
    await reload()
    return result
  }, [reload])

  return {...state, reload, create, update, remove, importCsv}
}
