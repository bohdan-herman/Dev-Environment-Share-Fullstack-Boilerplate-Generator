import express from 'express'

const app = express()
const port = process.env.PORT ?? 3000

app.get('/', (request, response) => {
  response.json({ message: 'Ahoj z Node.js' })
})

app.listen(port, () => console.log(`Server běží na portu ${port}`))
