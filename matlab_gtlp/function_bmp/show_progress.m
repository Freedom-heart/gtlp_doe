function [] = show_progress(DoeParm, x0, iter, loss, Figs)
    if min(size(x0))==1
        disp_dim = 1;
    else
        disp_dim = 2;
    end
    
    % plot phase
    if isfield(Figs,'FigGeo')
        % get physical model
        [dose2z,dose2phi,~] = get_phys(DoeParm);
        z = dose2z(x0);
        set(groot,'CurrentFigure',Figs.FigGeo);
        subplot(121)
        if disp_dim==1
            % 1D
            yyaxis left
            plot(DoeParm.pixelSize*(1:length(x0)),z,'-','LineWidth',1.5);
            ylim([0,4])
            xlabel('um')
            yyaxis right
            plot(DoeParm.pixelSize*(1:length(x0)),x0,'o','LineWidth',0.5);
            ylim([0,255])
            xlabel('Dose')
        else
            imagesc(DoeParm.pixelSize*(1:size(x0,2)),DoeParm.pixelSize*(1:size(x0,1)),z)
            colorbar
            caxis([0,4])
            xlabel('um'),ylabel('um')
        end
        title(['Max. Depth: ' num2str(max(z,[],'all')-min(z,[],'all')) ' um'])
        set(gca, 'linewidth',1.5, 'fontsize', 12);
        subplot(122)
        if disp_dim==1
            % 1D
            phi = dose2phi(x0);
            I = diffraction_fft(phi);
            stem(fftord(length(phi)),I);
            title('Diffrac. Eff.')
        end
        set(gca, 'linewidth',1.5, 'fontsize', 12);
        drawnow; 
    end
    % Plot loss trend over optimziation
    if isfield(Figs,'FigLoss')
        set(groot, 'CurrentFigure', Figs.FigLoss);
        plot(iter,loss,'ro', 'linewidth',2)
        hold on
        xlabel('Iteration')
        ylabel('Loss')
        set(gca, 'linewidth',1.5, 'fontsize', 12);
    end
end