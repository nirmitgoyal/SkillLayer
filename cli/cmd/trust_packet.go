package cmd

import (
	"fmt"

	"github.com/onyx-dot-app/onyx/cli/internal/exitcodes"
	"github.com/onyx-dot-app/onyx/cli/internal/iostreams"
	"github.com/onyx-dot-app/onyx/cli/internal/trustpacket"
	"github.com/spf13/cobra"
)

func newTrustPacketCmd(ios *iostreams.IOStreams) *cobra.Command {
	cmd := &cobra.Command{
		Use:   "trust-packet",
		Short: "Validate trust packet review artifacts",
		Long:  "Validate a local trust packet folder without requiring Onyx services, GitHub credentials, or Swish credentials.",
	}
	cmd.AddCommand(newTrustPacketValidateCmd(ios))
	cmd.AddCommand(newTrustPacketDemoCmd(ios))
	cmd.AddCommand(newTrustPacketPublishCmd(ios))
	return cmd
}

func newTrustPacketValidateCmd(ios *iostreams.IOStreams) *cobra.Command {
	return &cobra.Command{
		Use:   "validate <folder>",
		Short: "Validate a local trust packet folder",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			root := args[0]
			result := trustpacket.ValidateFolder(root)
			if result.Valid {
				fmt.Fprintf(ios.Out, "Trust packet valid: %s\n", root)
				return nil
			}
			for _, issue := range result.Issues {
				fmt.Fprintf(ios.ErrOut, "%s: %s\n", issue.Code, issue.Message)
			}
			return exitcodes.New(exitcodes.BadRequest, "trust packet validation failed")
		},
	}
}

func newTrustPacketDemoCmd(ios *iostreams.IOStreams) *cobra.Command {
	return &cobra.Command{
		Use:   "demo <folder>",
		Short: "Run the local trust packet demo fixture preview",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			output, result := trustpacket.DemoSummary(args[0])
			if !result.Valid {
				printTrustPacketIssues(ios, result)
				return exitcodes.New(exitcodes.BadRequest, "trust packet validation failed")
			}
			fmt.Fprint(ios.Out, output)
			return nil
		},
	}
}

func newTrustPacketPublishCmd(ios *iostreams.IOStreams) *cobra.Command {
	opts := struct {
		Draft  bool
		DryRun bool
	}{}

	cmd := &cobra.Command{
		Use:   "publish <folder>",
		Short: "Preview a draft trust packet review PR",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if !opts.Draft || !opts.DryRun {
				return exitcodes.New(exitcodes.BadRequest, "trust-packet publish requires --draft and --dry-run")
			}

			output, result := trustpacket.DraftPRPreview(args[0])
			if !result.Valid {
				printTrustPacketIssues(ios, result)
				return exitcodes.New(exitcodes.BadRequest, "trust packet validation failed")
			}
			fmt.Fprint(ios.Out, output)
			return nil
		},
	}
	cmd.Flags().BoolVar(&opts.Draft, "draft", false, "preview the draft review PR")
	cmd.Flags().BoolVar(&opts.DryRun, "dry-run", false, "print the PR preview without GitHub writes")
	return cmd
}

func printTrustPacketIssues(ios *iostreams.IOStreams, result trustpacket.Result) {
	for _, issue := range result.Issues {
		fmt.Fprintf(ios.ErrOut, "%s: %s\n", issue.Code, issue.Message)
	}
}
