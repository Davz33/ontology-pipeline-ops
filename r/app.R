# Nordkai control tower in R Shiny.
# Run from the repo root: shiny::runApp("r")

library(shiny)

csv_path <- ".demo-output/shipments.csv"

ui <- page_sidebar(
  title = "Nordkai shipments (R)",
  sidebar = sidebar(
    selectInput("hub", "Hub", choices = c("all")),
    helpText("Reads .demo-output/shipments.csv from the demo command.")
  ),
  tableOutput("ships")
)

server <- function(input, output, session) {
  ships <- reactive({
    if (!file.exists(csv_path)) {
      return(data.frame(note = "run python -m ontology_pipeline_ops demo first"))
    }
    read.csv(csv_path, stringsAsFactors = FALSE)
  })

  observe({
    rows <- ships()
    if ("hub_id" %in% names(rows)) {
      updateSelectInput(session, "hub", choices = c("all", sort(unique(rows$hub_id))))
    }
  })

  output$ships <- renderTable({
    rows <- ships()
    if (!identical(input$hub, "all") && "hub_id" %in% names(rows)) {
      rows <- rows[rows$hub_id == input$hub, , drop = FALSE]
    }
    rows
  })
}

shinyApp(ui, server)
